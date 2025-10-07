import os
import logging
import re
import json
import traceback
from datetime import datetime
from dotenv import load_dotenv
import pandas as pd

from telegram import Update, ForceReply
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# --- Configuration ---
# Load environment variables from a .env file
load_dotenv()

# Get the token from the environment variables.
# The bot will look for a .env file with TELEGRAM_TOKEN="your-token"
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
DATA_FILE = 'transaction_data.json'
SETTINGS_FILE = 'settings.json'
DEFAULT_SETTINGS = {
    'max_name_length': 20, 
    'closed_months': [],
    'export_date_format': '%Y-%m-%d'
}

# --- Logging Setup ---
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- Data Persistence ---

def load_data():
    """Loads accounts and transactions from a JSON file."""
    try:
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if 'accounts' not in data: data['accounts'] = []
            if 'transactions' not in data: data['transactions'] = []
            if 'next_transaction_id' not in data:
                max_id = max(t['id'] for t in data.get('transactions', []) if 'id' in t) if data.get('transactions') else 0
                data['next_transaction_id'] = max_id + 1
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        return {'accounts': [], 'transactions': [], 'next_transaction_id': 1}

def save_data(data):
    """Saves the given data (accounts, transactions) to a JSON file."""
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def load_settings():
    """Loads settings from a JSON file."""
    try:
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            settings = json.load(f)
            for key, value in DEFAULT_SETTINGS.items():
                if key not in settings:
                    settings[key] = value
            return settings
    except (FileNotFoundError, json.JSONDecodeError):
        return DEFAULT_SETTINGS.copy()

def save_settings(settings):
    """Saves the given settings to a JSON file."""
    with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump(settings, f, indent=4, ensure_ascii=False)

# --- Helper Functions ---
def normalize_month_string(month_str: str) -> str | None:
    """Normalizes a YYYY-M(M) string to YYYY-MM format, returns None if invalid."""
    if re.match(r'^\d{4}-\d{1,2}$', month_str):
        parts = month_str.split('-')
        return f"{parts[0]}-{parts[1].zfill(2)}"
    return None

def format_transaction_details(transaction):
    """Formats a transaction dictionary into a detailed string for display."""
    return f"ID: #{transaction.get('id', 'N/A')}, Date: {transaction['date']}, Name: {transaction['name']}, Value: {transaction['value']}, Account: {transaction['account']}"

# --- Error Handler ---

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log the error and send a telegram message to notify the user."""
    logger.error("Exception while handling an update:", exc_info=context.error)
    tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
    tb_string = "".join(tb_list)
    logger.error(tb_string)
    if isinstance(update, Update):
        await update.message.reply_text("An unexpected error occurred. The developer has been notified.")


# --- Command Handlers (now async) ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends a welcome message and instructions when the /start command is issued."""
    user = update.effective_user
    welcome_message = (
        f"Hi {user.mention_html()}!\n\n"
        "I am your personal transaction tracker bot.\n\n"
        "<b>Here's how to use me:</b>\n\n"
        "1. <b>Register accounts:</b>\n"
        "   `/registeracc Bank`\n\n"
        "2. <b>Log transactions:</b>\n"
        "   You can log a single transaction or multiple at once (each on a new line).\n"
        "   The date is optional (defaults to today) and can be in formats like `dd-mm-yyyy`, `dd/mm/yy`, etc.\n\n"
        "   <b>Examples:</b>\n"
        "   `Groceries 55.50; Bank`\n"
        "   `15.07.2025 Lunch 12; Cash`\n\n"
        "<b>Available Commands:</b>\n"
        "/registeracc &lt;name&gt; - Add an account.\n"
        "/unregisteracc &lt;name&gt; - Remove an account.\n"
        "/view [*|#&lt;ID&gt;|&lt;YYYY-MM&gt;] - View transactions.\n"
        "/export [*|&lt;YYYY-MM&gt;] - Export transactions to CSV.\n"
        "/remove #&lt;ID&gt;... - Remove one or more specific transactions.\n"
        "/closemonth &lt;YYYY-MM&gt; - Hide a month's transactions.\n"
        "/reopenmonth &lt;YYYY-MM&gt; - Unhide a month's transactions.\n"
        "/undo - Undo the last transaction entry.\n"
        "/redo - Redo the last undone transaction entry.\n"
        "/setnamelength &lt;length&gt; - Adjust display name length.\n"
        "/setdateformat &lt;format&gt; - Set the export date format (e.g., %d-%m-%Y).\n"
        "/reset - Delete ALL transactions.\n"
        "/resetsettings - Reset all settings.\n"
        "/help - Show this message again."
    )
    await update.message.reply_html(welcome_message)

async def register_account(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Registers a new account."""
    if not context.args:
        await update.message.reply_text("Please provide an account name. Usage: /registeracc <name>")
        return
    account_name = " ".join(context.args).strip()
    data = load_data()
    if account_name in data['accounts']:
        await update.message.reply_text(f"Account '{account_name}' is already registered.")
    else:
        data['accounts'].append(account_name)
        save_data(data)
        await update.message.reply_text(f"✅ Account '{account_name}' registered successfully!")

async def unregister_account(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Unregisters an existing account."""
    if not context.args:
        await update.message.reply_text("Please provide an account name. Usage: /unregisteracc <name>")
        return
    account_name = " ".join(context.args).strip()
    data = load_data()
    if account_name not in data['accounts']:
        await update.message.reply_text(f"Account '{account_name}' is not registered.")
    else:
        data['accounts'].remove(account_name)
        save_data(data)
        await update.message.reply_text(f"🗑️ Account '{account_name}' has been unregistered.")

async def set_name_length(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sets the max character length for transaction names and saves it."""
    settings = load_settings()
    try:
        if not context.args:
            current_length = settings.get('max_name_length', DEFAULT_SETTINGS['max_name_length'])
            await update.message.reply_text(f"Current max name length is {current_length}.\nUsage: /setnamelength <number>")
            return
        length = int(context.args[0])
        if length < 5:
            await update.message.reply_text("Please choose a length of 5 or greater.")
            return
        settings['max_name_length'] = length
        save_settings(settings)
        await update.message.reply_text(f"✅ Max transaction name length set to {length}.")
    except (IndexError, ValueError):
        await update.message.reply_text("Invalid number. Please provide a whole number. Usage: /setnamelength <number>")

async def set_date_format(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sets the date format for CSV exports."""
    settings = load_settings()
    try:
        if not context.args:
            current_format = settings.get('export_date_format', DEFAULT_SETTINGS['export_date_format'])
            await update.message.reply_text(f"Current export date format is `{current_format}`.\nUsage: /setdateformat <format>\n(e.g., `%d-%m-%Y`)", parse_mode=ParseMode.MARKDOWN)
            return
        
        date_format = " ".join(context.args)
        # Test the format to ensure it's valid
        datetime.now().strftime(date_format)
        
        settings['export_date_format'] = date_format
        save_settings(settings)
        await update.message.reply_text(f"✅ Export date format set to `{date_format}`.", parse_mode=ParseMode.MARKDOWN)

    except (IndexError, ValueError):
        await update.message.reply_text("Invalid date format. Please provide a valid format string (e.g., `%Y-%m-%d`).")

async def close_month(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Closes a month, hiding its transactions from default view."""
    if not context.args:
        await update.message.reply_text("Please provide a month to close. Usage: /closemonth YYYY-MM")
        return
    
    month_str = normalize_month_string(context.args[0])
    if not month_str:
        await update.message.reply_text("Invalid format. Please use YYYY-MM (e.g., 2025-07).")
        return

    settings = load_settings()
    if month_str not in settings['closed_months']:
        settings['closed_months'].append(month_str)
        save_settings(settings)
        await update.message.reply_text(f"🗓️ Month {month_str} has been closed. Its transactions are now hidden by default.")
    else:
        await update.message.reply_text(f"Month {month_str} is already closed.")

async def reopen_month(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reopens a previously closed month."""
    if not context.args:
        await update.message.reply_text("Please provide a month to reopen. Usage: /reopenmonth YYYY-MM")
        return
    
    month_str = normalize_month_string(context.args[0])
    if not month_str:
        await update.message.reply_text("Invalid format. Please use YYYY-MM (e.g., 2025-07).")
        return

    settings = load_settings()
    if month_str in settings['closed_months']:
        settings['closed_months'].remove(month_str)
        save_settings(settings)
        await update.message.reply_text(f"🗓️ Month {month_str} has been reopened.")
    else:
        await update.message.reply_text(f"Month {month_str} was not closed.")

async def view_transactions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Displays all transactions in a table or a single transaction in detail."""
    data = load_data()
    settings = load_settings()
    transactions = data.get('transactions', [])
    
    transactions_to_display = transactions
    
    if context.args:
        arg = context.args[0]
        month_str = normalize_month_string(arg)

        if arg.startswith('#') and arg[1:].isdigit():
            transaction_id_to_view = int(arg[1:])
            transaction = next((t for t in transactions if t.get('id') == transaction_id_to_view), None)
            if transaction:
                detail_message = format_transaction_details(transaction)
                await update.message.reply_html(f"<b>Transaction Details</b>\n\n<pre>{detail_message}</pre>")
            else:
                await update.message.reply_text(f"Transaction with ID #{transaction_id_to_view} not found.")
            return
        elif month_str:
            transactions_to_display = [t for t in transactions if t['date'].startswith(month_str)]
        elif arg != '*':
             await update.message.reply_text("Invalid argument. Use *, #<ID>, or YYYY-MM.")
             return
    else:
        closed_months = tuple(settings.get('closed_months', []))
        if closed_months:
            transactions_to_display = [t for t in transactions if not t['date'].startswith(closed_months)]

    if not transactions_to_display:
        await update.message.reply_text("No transactions to show. Use `/view *` or `/view YYYY-MM` to see more.")
        return
        
    try:
        df = pd.DataFrame(transactions_to_display)
        if 'id' not in df.columns: df['id'] = 'N/A'
        df['date'] = pd.to_datetime(df['date'], format='%Y-%m-%d')
        df = df.sort_values(by=['date', 'id'])
        df['date'] = df['date'].dt.strftime('%d-%m-%Y')
        
        max_name_length = settings.get('max_name_length', DEFAULT_SETTINGS['max_name_length'])
        df['name'] = df['name'].apply(lambda x: (x[:max_name_length-3] + '...') if len(str(x)) > max_name_length else x)

        df = df[['id', 'date', 'name', 'value', 'account']]
        df.rename(columns={'id': '#', 'date': 'Date', 'name': 'Name', 'value': 'Value', 'account': 'Account'}, inplace=True)
        table_string = df.to_string(index=False)
        output_message = f"<pre>{table_string}</pre>"
        
        if len(output_message) > 4096:
            await update.message.reply_text("The transaction table is too large to display. Sending as a text file.")
            file_path = "transactions.txt"
            with open(file_path, "w", encoding='utf-8') as f: f.write(table_string)
            with open(file_path, "rb") as doc:
                await context.bot.send_document(chat_id=update.effective_chat.id, document=doc, filename="transactions.txt")
            os.remove(file_path)
        else:
            await update.message.reply_html(output_message)
    except Exception as e:
        logger.error(f"Error creating view: {e}")
        await update.message.reply_text("Sorry, an error occurred while generating the transaction view.")

async def export_data(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Exports all transaction data to a pivoted CSV file."""
    data = load_data()
    settings = load_settings()
    transactions = data.get('transactions', [])
    
    transactions_to_export = transactions

    if context.args:
        arg = context.args[0]
        month_str = normalize_month_string(arg)
        if month_str:
            transactions_to_export = [t for t in transactions if t['date'].startswith(month_str)]
        elif arg != '*':
             await update.message.reply_text("Invalid argument. Use * or YYYY-MM.")
             return
    else:
        closed_months = tuple(settings.get('closed_months', []))
        if closed_months:
            transactions_to_export = [t for t in transactions if not t['date'].startswith(closed_months)]

    if not transactions_to_export:
        await update.message.reply_text("No transactions to export. Use `/export *` or `/export YYYY-MM` to see more.")
        return
        
    try:
        df = pd.DataFrame(transactions_to_export)
        df['date'] = pd.to_datetime(df['date'], format='%Y-%m-%d')
        df = df.sort_values(by='date')
        
        date_format = settings.get('export_date_format', DEFAULT_SETTINGS['export_date_format'])
        df['date'] = df['date'].dt.strftime(date_format)
        
        pivot_df = df.pivot_table(index=['date', 'name'], columns='account', values='value').reset_index()
        all_accounts = sorted(list(set(data['accounts'] + df['account'].unique().tolist())))
        for acc in all_accounts:
            if acc not in pivot_df.columns:
                pivot_df[acc] = None
        column_order = ['date', 'name'] + all_accounts
        pivot_df = pivot_df[column_order].fillna('0')
        
        for col in pivot_df.columns: pivot_df[col] = pivot_df[col].astype(str)

        csv_file_path = 'transactions_pivoted.csv'
        pivot_df.to_csv(csv_file_path, index=False, encoding='utf-8-sig')
        await update.message.reply_text("Here are your transactions in a pivoted CSV format:")
        with open(csv_file_path, 'rb') as doc:
            await context.bot.send_document(chat_id=update.effective_chat.id, document=doc, filename='transactions.csv')
        os.remove(csv_file_path)
    except Exception as e:
        logger.error(f"Error exporting data: {e}")
        await update.message.reply_text("Sorry, an error occurred while exporting your data.")

async def remove_transaction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Removes one or more specific transactions by ID."""
    if 'undo_stack' not in context.user_data: context.user_data['undo_stack'] = []
    if 'redo_stack' not in context.user_data: context.user_data['redo_stack'] = []

    if not context.args:
        await update.message.reply_text("Please provide at least one transaction ID to remove. Usage: /remove #<ID> ...")
        return

    ids_to_remove = []
    invalid_args = []
    for arg in context.args:
        if arg.startswith('#') and arg[1:].isdigit():
            ids_to_remove.append(int(arg[1:]))
        else:
            invalid_args.append(arg)
    
    if not ids_to_remove:
        await update.message.reply_text(f"Invalid format. Please provide valid transaction IDs (e.g., #31).")
        return

    data = load_data()
    transactions_to_remove = [t for t in data['transactions'] if t.get('id') in ids_to_remove]
    found_ids = {t['id'] for t in transactions_to_remove}
    not_found_ids = set(ids_to_remove) - found_ids

    if transactions_to_remove:
        data['transactions'] = [t for t in data['transactions'] if t.get('id') not in found_ids]
        save_data(data)
        # Add to undo stack for potential redo
        context.user_data['undo_stack'].append(transactions_to_remove)
        context.user_data['redo_stack'].clear()

    if found_ids:
        removed_messages = [format_transaction_details(t) for t in transactions_to_remove]
        removed_msg_block = "\n".join(removed_messages)
        await update.message.reply_html(f"🗑️ Removed {len(transactions_to_remove)} transaction(s):\n\n<pre>{removed_msg_block}</pre>")
    
    if not_found_ids:
        await update.message.reply_text(f"Could not find transaction(s) with ID(s): {', '.join(f'#{nfid}' for nfid in sorted(list(not_found_ids)))}.")
    if invalid_args:
        await update.message.reply_text(f"Invalid argument(s): {', '.join(invalid_args)}.")

async def undo_transaction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Undoes the last action (add or remove)."""
    if 'undo_stack' not in context.user_data or not context.user_data['undo_stack']:
        await update.message.reply_text("Nothing to undo.")
        return
        
    undone_batch = context.user_data['undo_stack'].pop()
    if 'redo_stack' not in context.user_data: context.user_data['redo_stack'] = []
    context.user_data['redo_stack'].append(undone_batch)
    
    data = load_data()
    current_ids = {t['id'] for t in data['transactions']}
    
    # Smart Undo: Check if the items are already present to determine action
    # If the first item of the batch is already in the data, we are undoing an ADDITION (so we must remove).
    if undone_batch[0]['id'] in current_ids:
        ids_to_remove = {t['id'] for t in undone_batch}
        data['transactions'] = [t for t in data['transactions'] if t['id'] not in ids_to_remove]
        action_text = "Undone"
    # Otherwise, we are undoing a REMOVAL (so we must add back).
    else:
        data['transactions'].extend(undone_batch)
        action_text = "Restored"

    save_data(data)
    
    undone_messages = [format_transaction_details(t) for t in undone_batch]
    undone_msg_block = "\n".join(undone_messages)
    await update.message.reply_html(f"↩️ {action_text} {len(undone_batch)} transaction(s):\n\n<pre>{undone_msg_block}</pre>")

async def redo_transaction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Redoes the last undone action."""
    if 'redo_stack' not in context.user_data or not context.user_data['redo_stack']:
        await update.message.reply_text("Nothing to redo.")
        return
        
    redone_batch = context.user_data['redo_stack'].pop()
    if 'undo_stack' not in context.user_data: context.user_data['undo_stack'] = []
    context.user_data['undo_stack'].append(redone_batch)
    
    data = load_data()
    current_ids = {t['id'] for t in data['transactions']}
    
    # Smart Redo: Check if the items are present to determine action
    # If the first item is NOT in the data, we are redoing an ADDITION.
    if redone_batch[0]['id'] not in current_ids:
        data['transactions'].extend(redone_batch)
        action_text = "Redone"
    # Otherwise, we are redoing a REMOVAL.
    else:
        ids_to_remove = {t['id'] for t in redone_batch}
        data['transactions'] = [t for t in data['transactions'] if t['id'] not in ids_to_remove]
        action_text = "Re-removed"

    save_data(data)
    
    redone_messages = [format_transaction_details(t) for t in redone_batch]
    redone_msg_block = "\n".join(redone_messages)
    await update.message.reply_html(f"↪️ {action_text} {len(redone_batch)} transaction(s):\n\n<pre>{redone_msg_block}</pre>")

async def reset_all_data(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Clears all accounts and transactions."""
    save_data({'accounts': [], 'transactions': [], 'next_transaction_id': 1})
    await update.message.reply_text("💥 All accounts and transactions have been reset.")

async def reset_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Resets all settings to their default values."""
    save_settings(DEFAULT_SETTINGS.copy())
    await update.message.reply_text("⚙️ All settings have been reset to their defaults.")

def _parse_line_as_transaction(line: str, data: dict) -> tuple[dict | None, str]:
    """Parses a single line of text as a transaction, assigns an ID, and returns the record or an error."""
    pattern = re.compile(r'((?:\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?)\s+)?(.+?)\s+([\d,.]+)\s*;\s*(.+)', re.IGNORECASE)
    match = pattern.match(line)
    if not match: return None, f"Format error: `{line}`"
    date_str, name, value_str, account = [s.strip() for s in match.groups('')]
    if account not in data['accounts']: return None, f"Account '{account}' not registered in line: `{line}`"
    try:
        if date_str:
            clean_date_str = date_str.replace('/', '.').replace('-', '.')
            parts = clean_date_str.split('.')
            if len(parts) == 2:
                clean_date_str += f'.{datetime.now().year}'
                date_format = '%d.%m.%Y'
            elif len(parts) == 3 and len(parts[2]) == 4:
                date_format = '%d.%m.%Y'
            else:
                date_format = '%d.%m.%y'
            dt = datetime.strptime(clean_date_str, date_format)
        else:
            dt = datetime.now()
        formatted_date = dt.strftime('%Y-%m-%d')
    except ValueError: return None, f"Invalid date in line: `{line}`"
    try: value = float(value_str.replace(',', ''))
    except ValueError: return None, f"Invalid value in line: `{line}`"
    transaction_id = data.get('next_transaction_id', 1)
    transaction_record = {'id': transaction_id, 'date': formatted_date, 'name': name, 'value': value, 'account': account}
    data['next_transaction_id'] = transaction_id + 1
    return transaction_record, f"`#{transaction_id}: {name} | {value} | {account}`"

async def handle_transaction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Parses a text message to log one or more transactions, separated by newlines."""
    if 'undo_stack' not in context.user_data: context.user_data['undo_stack'] = []
    if 'redo_stack' not in context.user_data: context.user_data['redo_stack'] = []
    
    message_text = update.message.text.strip()
    lines = [line.strip() for line in message_text.split('\n') if line.strip()]
    if not lines: return
    
    data = load_data()
    new_transactions, success_messages, error_messages = [], [], []
    
    for line in lines:
        record, message = _parse_line_as_transaction(line, data)
        if record:
            new_transactions.append(record)
            success_messages.append(message)
        else:
            error_messages.append(message)
            
    if new_transactions:
        data['transactions'].extend(new_transactions)
        save_data(data)
        context.user_data['undo_stack'].append(new_transactions)
        context.user_data['redo_stack'].clear()

    reply_parts = []
    if success_messages: reply_parts.append("<b>✅ Transactions Logged:</b>\n" + "\n".join(success_messages))
    if error_messages: reply_parts.append("<b>❌ Errors:</b>\n" + "\n".join(error_messages))
    if reply_parts: await update.message.reply_html("\n\n".join(reply_parts))

def main() -> None:
    """Start the bot."""
    if not TELEGRAM_TOKEN:
        logger.error("TELEGRAM_TOKEN not found! Please create a .env file with your bot token.")
        return
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", start))
    application.add_handler(CommandHandler("registeracc", register_account))
    application.add_handler(CommandHandler("unregisteracc", unregister_account))
    application.add_handler(CommandHandler("view", view_transactions))
    application.add_handler(CommandHandler("export", export_data))
    application.add_handler(CommandHandler("undo", undo_transaction))
    application.add_handler(CommandHandler("redo", redo_transaction))
    application.add_handler(CommandHandler("remove", remove_transaction))
    application.add_handler(CommandHandler("reset", reset_all_data))
    application.add_handler(CommandHandler("setnamelength", set_name_length))
    application.add_handler(CommandHandler("setdateformat", set_date_format))
    application.add_handler(CommandHandler("resetsettings", reset_settings))
    application.add_handler(CommandHandler("closemonth", close_month))
    application.add_handler(CommandHandler("reopenmonth", reopen_month))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_transaction))
    application.add_error_handler(error_handler)
    logger.info("Bot started and polling...")
    application.run_polling()

if __name__ == '__main__':
    main()
