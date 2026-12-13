import sys

from . import billing, reports, storage


def main(args):
    products = storage.load_products(args[0])
    invoice = billing.make_invoice(storage.load_cart(args[1]), products)
    print(reports.as_csv(invoice) if "--csv" in args else reports.as_text(invoice), end="\n" if "--csv" not in args else "")


if __name__ == "__main__":
    main(sys.argv[1:])
