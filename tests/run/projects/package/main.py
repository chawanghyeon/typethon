import app.routers.orders as orders
from app import Item, total
from app.routers import users


def main() -> None:
    items = [Item("a", 3), Item("b", 4)]
    print(total(items))
    print(users.names(items))
    print(orders.count(items))
    print(items[0])


if __name__ == "__main__":
    main()
