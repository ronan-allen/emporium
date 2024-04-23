import os
import re
def rename_directories(directory):
    for root, dirs, _ in os.walk(directory):
        for d in dirs:
            old_name = os.path.join(root, d)
            new_name = re.sub(r'\[[^\]]*\]|\([^)]*\)', '', old_name).strip()
            if new_name != old_name:
                try:
                    os.rename(old_name, new_name)
                    print("\033[92mRenamed:\033[0m", old_name, "->", new_name)
                except Exception as e:
                    print("\033[91mError renaming:\033[0m", old_name, "->", new_name)
                    print("\033[91m{}\033[0m".format(str(e)))
def main():
    directory = '/path/to/directory' # Need to change this to your desired directory. 
    rename_directories(directory)
if __name__ == "__main__":
    main()
