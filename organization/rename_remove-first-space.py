# ========================================
# ==       ======  =====  ====  ==  ====  =
# ==  ====  ====    ====  ====  ==  ====  =
# ==  ====  ===  ==  ===  ====  ==  ====  =
# ==  ===   ==  ====  ==  ====  ==  ====  =
# ==      ====  ====  ==   ==   ==        =
# ==  ====  ==        ===  ==  ===  ====  =
# ==  ====  ==  ====  ===  ==  ===  ====  =
# ==  ====  ==  ====  ====    ====  ====  =
# ==  ====  ==  ====  =====  =====  ====  =
# ========================================
#
# Script Name  : rename_remove-first-space.py
# Author       : [Your Name]
# Date         : [Current Date]
# Description  : This script will rename directories in the current directory by removing any leading spaces from their names.
#
# ========================================
import os

def rename_directories():
    # Get the list of directories in the current directory
    directories = [d for d in os.listdir() if os.path.isdir(d)]

    # Iterate through each directory
    for directory in directories:
        # Check if the directory name starts with a space
        if directory.startswith(' '):
            # Remove the leading space and rename the directory
            new_name = directory.lstrip()
            os.rename(directory, new_name)
            print(f"Renamed '{directory}' to '{new_name}'")

if __name__ == "__main__":
    rename_directories()
