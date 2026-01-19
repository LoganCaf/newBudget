import hashlib


class Hash():
    def __init__(self):
        self.hasher = hashlib.sha512()

    def myHash(self,word):
        self.hasher.update(word.encode())
        digest = self.hasher.hexdigest()
        final = ""
        for i in range(0,len(digest),2):
            final += chr(int(digest[i:i+2], 16))
        return final