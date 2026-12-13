# shop

Products, carts and invoices for a small shop, standard library only. Run the tests with `python -m unittest`.

    python -m shop data/products.json data/cart.json            # print the invoice
    python -m shop data/products.json data/cart.json --csv      # the same as CSV

## Money (planned, the code still uses floats)

- Inside the program every amount is an `int` in cents, in a name that ends in `_cents`: `Product.price_cents`,
  `Line.net_cents`, `Line.discount_cents`, `Line.tax_cents`, `Line.gross_cents`, `Invoice.net_cents`,
  `Invoice.discount_cents`, `Invoice.tax_cents`, `Invoice.gross_cents`, `Invoice.shipping_cents`. The old names
  (`price`, `net`, ...) are gone.
- `money.parse(text) -> int` reads `"12.5"`, `"12.50"`, `"12"` and `"-3.05"`, and raises `ValueError` for anything
  else, also for more than two decimals. `money.format(cents) -> str` gives `"1,234.50"` and `"-0.05"`.
  `money.percent(cents, rate) -> int` takes a rate in percent (int, or text such as `"12.5"`), and rounds half a
  cent away from zero.
- Rounding happens per line: first the discount, then the tax on net minus discount. Invoice totals are sums of
  the rounded lines.
- Product files are written as version 2: `{"version": 2, "products": [{"sku", "name", "price_cents", "tax_rate"}]}`.
  Version 1 files (a plain list, with `price` as a JSON number such as `19.9`) can still be read, and no cent may
  be lost on the way. The `tax_rate` and the discount rates stay as they are.
- What `python -m shop` prints keeps its format, only wrong cents change.
