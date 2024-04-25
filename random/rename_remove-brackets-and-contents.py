import os
import re
import sys

def rename_directories(directory, dryrun=False):
    for root, dirs, _ in os.walk(directory):
        for d in dirs:
            old_name = os.path.join(root, d)
            new_name = re.sub(r'\[[^\]]*\]|\([^)]*\)', '', old_name).strip()
            if new_name != old_name:
                print(f"Would rename: {old_name} -> {new_name}")
                if not dryrun:
                    try:
                        os.rename(old_name, new_name)
                        print("\033[92mRenamed:\033[0m", old_name, "->", new_name)
                    except Exception as e:
                        print("\033[91mError renaming:\033[0m", old_name, "->", new_name)
                        print("\033[91m{}\033[0m".format(str(e)))

def main():
    # Get current directory
    directory = os.getcwd()
    dryrun = False

    # Check for command-line argument 'dryrun'
    if len(sys.argv) > 1 and sys.argv[1].lower() == 'dryrun':
        dryrun = True

    rename_directories(directory, dryrun)

if __name__ == "__main__":
    main()
