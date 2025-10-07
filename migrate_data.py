import json
import os
import argparse

def migrate_data(data_file_path):
    """
    One-time script to add sequential IDs to existing transactions
    and initialize the 'next_transaction_id' counter.
    
    Args:
        data_file_path (str): The path to the transaction data JSON file.
    """
    print(f"Attempting to migrate data file: {data_file_path}")

    # --- 1. Check if the data file exists ---
    if not os.path.exists(data_file_path):
        print(f"Error: Data file '{data_file_path}' not found. Nothing to migrate.")
        return

    # --- 2. Load the data ---
    try:
        with open(data_file_path, 'r') as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        print(f"Error: Could not read or parse '{data_file_path}'. Please check the file.")
        return

    transactions = data.get('transactions', [])

    # --- 3. Check if migration is needed ---
    if transactions and 'id' in transactions[0]:
        print("Migration not needed. Transactions already have IDs.")
        return
        
    if 'next_transaction_id' in data:
        print("Migration not needed. 'next_transaction_id' key already exists.")
        return

    # --- 4. Perform the migration ---
    print("Migration needed. Assigning IDs to existing transactions...")
    
    next_id = 1
    for transaction in transactions:
        transaction['id'] = next_id
        next_id += 1
    
    data['transactions'] = transactions
    data['next_transaction_id'] = next_id
    
    # --- 5. Save the updated data ---
    try:
        with open(data_file_path, 'w') as f:
            json.dump(data, f, indent=4)
        print(f"✅ Migration successful! {len(transactions)} transactions updated.")
        print(f"Next transaction ID is set to: {next_id}")
    except Exception as e:
        print(f"Error: Could not save the updated data file. {e}")


if __name__ == '__main__':
    # --- Set up argument parser ---
    parser = argparse.ArgumentParser(
        description="Migrate transaction data by adding unique IDs to transactions.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        'file_path',
        help="The path to the transaction data file."
    )
    args = parser.parse_args()

    # --- Call the migration function with the provided path ---
    migrate_data(args.file_path)
