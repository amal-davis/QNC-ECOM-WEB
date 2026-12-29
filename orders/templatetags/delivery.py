"""The delivery charge for the product page and the cart, which show it before checkout.

    {% load delivery %}{% usual_delivery as delivery %}{% if delivery %}{{ delivery.charge|inr }}

A template tag, so catalog and cart need no import from orders (docs/DATA_MODEL.md, "App
dependencies").
"""

from django import template

from orders.delivery import usual_charge

register = template.Library()


@register.simple_tag
def usual_delivery():
    return usual_charge()
