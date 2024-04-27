import os

def remove_leading_spaces():
    cwd = os.getcwd()
    for item in os.listdir(cwd):
        if os.path.isdir(item):
            new_name = item.lstrip()
            if new_name != item:
                os.rename(item, new_name)
                print(f"Renamed '{item}' to '{new_name}'")
              
remove_leading_spaces()
