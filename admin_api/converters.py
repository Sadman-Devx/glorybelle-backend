"""URL converters for the admin API."""


class OrderRefConverter:
    """
    Accepts an order's numeric id (``68``) OR its order number (``GB-20261129-A1B2``) and always
    hands the view the integer primary key.

    The admin storefront shows and links orders by number; the API's views and services work on
    ``pk``. Resolving the number here keeps every view, service and permission check unchanged.
    Unknown numbers do not match the URL at all -> a plain 404.
    """

    regex = r"[0-9]+|[A-Za-z0-9][A-Za-z0-9_-]{2,63}"

    def to_python(self, value):
        if value.isdigit():
            return int(value)
        from apps.orders.models import Order

        pk = Order.objects.filter(order_number=value).values_list("pk", flat=True).first()
        if pk is None:
            raise ValueError(value)       # Django: "this URL pattern does not match" -> 404
        return pk

    def to_url(self, value):
        return str(value)
