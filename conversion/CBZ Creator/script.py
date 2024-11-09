import os
import shutil
import sys

def convert_to_cbz(directory):
    """Converts all subdirectories in a given directory to CBZ format."""
    if not os.path.isdir(directory):
        print(f"Error: Directory '{directory}' not found.")
        return
    
    is_delete = input("Do you want to delete the folders after conversion [Y/N]: ").strip().upper()
    print("\nConverted:")
    
    for item in os.listdir(directory):
        item_path = os.path.join(directory, item)
        if os.path.isdir(item_path):
            # Create a ZIP archive of the folder
            shutil.make_archive(item_path, 'zip', item_path)
            # Rename the ZIP to CBZ
            os.rename(f"{item_path}.zip", f"{item_path}.cbz")
            if is_delete == "Y":
                shutil.rmtree(item_path)
            print(f"-- {item}.cbz")
    
    print("\nFinished\n")

def main():
    """Main function to execute the convert_to_cbz function."""
    directory = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    convert_to_cbz(directory)

if __name__ == "__main__":
    main()
