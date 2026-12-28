def cart_context(request):

    cart = request.session.get('cart', {})

    count = sum(
        int(item.get('quantity', 0))
        for item in cart.values()
    )

    return {
        'cart_count': count
    }