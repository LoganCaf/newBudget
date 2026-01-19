import os

def id(file):
    if os.path.isfile("IDS/"+file):
        with open("IDS/"+file, "r") as f:
            id = int(f.read())
    else:
        id = 0
    with open("IDS/"+file, "w") as f:
        f.write(str(id + 1))
    return id