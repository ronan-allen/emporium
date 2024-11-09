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
# Script Name  : rename_remove-brackets-and-contents.py
# Author       : Ronan Allen
# Date         : 10/10/2024
# Description  : This script removes brackets and their contents from directory names,
#                as well as leading spaces. It can do a dry run to preview changes.
#
# ========================================

import os
import re
import sys

def rename_directories(directory, dryrun=False):
    for root, dirs, _ in os.walk(directory):
        for d in dirs:
            old_name = os.path.join(root, d)
            new_dir_name = re.sub(r'^\s+', '', d)
            new_dir_name = re.sub(r'\[[^\]]*\]|\([^)]*\)|\{[^}]*\}', '', new_dir_name).strip()
            new_name = os.path.join(root, new_dir_name)
            if new_name != old_name:
                if dryrun:
                    print("\033[91mOld Directory:\033[0m", old_name)
                    print("\033[92mNew Directory:\033[0m", new_name)
                    print("\n")  # Line break between entries
                else:
                    try:
                        os.rename(old_name, new_name)
                        print("\033[92mRenamed:\033[0m", old_name, "->", new_name)
                    except Exception as e:
                        print("\033[91mError renaming:\033[0m", old_name, "->", new_name)
                        print("\033[91m{}\033[0m".format(str(e)))
        break  # Stop os.walk after the first iteration at the current directory level

def main():
    directory = os.getcwd()
    dryrun = False

    if len(sys.argv) > 1 and sys.argv[1].lower() == 'dryrun':
        dryrun = True

    rename_directories(directory, dryrun)

if __name__ == "__main__":
    main()
