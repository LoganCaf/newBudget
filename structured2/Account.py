class Account:
    def __init__(self, account_name, balance=0, owner="None"):
        self.account_name = account_name
        self.balance = balance
        self.owner = owner
    
    def update(self,balance, owner=None):
        self.balance = balance
        if owner is not None:
            self.owner = owner
    
    def values(self):
        return {"name": self.account_name, "owner": self.owner, "balance": self.balance}
