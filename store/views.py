from django.shortcuts import render
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import render, get_object_or_404
from django.db.models import Q
from .models import Product, Category
from django.db import transaction
from django.db.models import Q

from django.shortcuts import (
    render,
    get_object_or_404,
    redirect
)

from .models import Product, Category, Order, OrderItem


def _cart_rows(request):

    cart = request.session.get('cart', {})

    rows = []
    total = Decimal('0.00')

    for key, data in cart.items():

        try:
            product = Product.objects.get(
                pk=int(key),
                is_available=True
            )
        except (Product.DoesNotExist, ValueError):
            continue

        qty = max(1, int(data.get('quantity', 1)))

        subtotal = product.price * qty

        rows.append({
            'product': product,
            'quantity': qty,
            'subtotal': subtotal
        })

        total += subtotal

    return rows, total






def home(request):

    featured = Product.objects.filter(
        is_available=True,
        is_featured=True
    )[:8]

    if not featured:
        featured = Product.objects.filter(
            is_available=True
        )[:8]

    essentials = Category.objects.filter(
        name__iexact="Essentials",
        parent__isnull=True
    ).first()

    accessories = Category.objects.filter(
        name__iexact="Accessories",
        parent__isnull=True
    ).first()

    essentials_products = Product.objects.filter(
        category=essentials,
        is_available=True
    )[:8] if essentials else Product.objects.none()

    accessory_sections = []

    if accessories:
        subcategories = accessories.subcategories.all()

        for category in subcategories:
            products = category.products.filter(
                is_available=True
            )[:4]

            if products.exists():
                accessory_sections.append({
                    "category": category,
                    "products": products
                })

    return render(
        request,
        "store/home.html",
        {
            "featured": featured,
            "categories": Category.objects.filter(
                parent__isnull=True
            )[:6],
            "essentials": essentials,
            "accessories": accessories,
            "essentials_products": essentials_products,
            "accessory_sections": accessory_sections,
        }
    )



def product_list(request):

    products = Product.objects.filter(
        is_available=True
    ).select_related("category", "category__parent")

    selected_category = request.GET.get("category", "")
    search = request.GET.get("q", "")

    current_category = None

    if selected_category:
        current_category = Category.objects.filter(
            slug=selected_category
        ).first()

        if current_category is not None:

            if current_category.parent_id is None:
                products = products.filter(
                    Q(category=current_category) |
                    Q(category__parent=current_category)
                )
            else:
                products = products.filter(
                    category=current_category
                )

        else:
            products = Product.objects.none()

    if search:
        products = products.filter(
            Q(name__icontains=search) |
            Q(description__icontains=search) |
            Q(category__name__icontains=search)
        )

    categories = Category.objects.filter(
        parent__isnull=True
    )

    return render(
        request,
        "store/product_list.html",
        {
            "products": products,
            "categories": categories,
            "current_category": current_category,
            "search": search,
        }
    )

def product_detail(request, slug):

    product = get_object_or_404(
        Product,
        slug=slug,
        is_available=True
    )

    if product.category:

        related = Product.objects.filter(
            is_available=True,
            category=product.category
        ).exclude(
            pk=product.pk
        )[:4]

    else:
        related = Product.objects.none()

    return render(
        request,
        'store/product_detail.html',
        {
            'product': product,
            'related': related
        }
    )


def cart_add(request, product_id):

    if request.method != 'POST':
        return redirect('product_list')

    product = get_object_or_404(
        Product,
        pk=product_id,
        is_available=True
    )

    cart = request.session.get('cart', {})

    key = str(product.id)

    current = int(
        cart.get(key, {}).get('quantity', 0)
    )

    if current < product.stock:

        cart[key] = {
            'quantity': current + 1
        }

        request.session['cart'] = cart

        messages.success(
            request,
            f'{product.name} added to your bag.'
        )

    else:

        messages.warning(
            request,
            'Sorry, available stock limit reached.'
        )

    return redirect(
        request.POST.get('next') or 'cart'
    )


def cart_detail(request):

    rows, total = _cart_rows(request)

    return render(
        request,
        'store/cart.html',
        {
            'rows': rows,
            'total': total
        }
    )


def cart_update(request, product_id):

    if request.method == 'POST':

        cart = request.session.get('cart', {})

        key = str(product_id)

        if key in cart:

            try:
                qty = int(
                    request.POST.get('quantity', 1)
                )
            except ValueError:
                qty = 1

            product = get_object_or_404(
                Product,
                pk=product_id
            )

            if qty <= 0:

                cart.pop(key)

            elif qty <= product.stock:

                cart[key] = {
                    'quantity': qty
                }

            else:

                messages.warning(
                    request,
                    f'Only {product.stock} items are available.'
                )

            request.session['cart'] = cart

    return redirect('cart')


def cart_remove(request, product_id):

    cart = request.session.get('cart', {})

    cart.pop(str(product_id), None)

    request.session['cart'] = cart

    messages.info(
        request,
        'Item removed from your bag.'
    )

    return redirect('cart')


@login_required
def checkout(request):

    rows, total = _cart_rows(request)

    if not rows:

        messages.info(
            request,
            'Your bag is empty. Add something before checkout.'
        )

        return redirect('product_list')

    if request.method == 'POST':

        full_name = request.POST.get(
            'full_name', ''
        ).strip()

        email = request.POST.get(
            'email', ''
        ).strip()

        phone = request.POST.get(
            'phone', ''
        ).strip()

        address = request.POST.get(
            'address', ''
        ).strip()

        city = request.POST.get(
            'city', ''
        ).strip()

        postal = request.POST.get(
            'postal_code', ''
        ).strip()

        if not all([
            full_name,
            email,
            phone,
            address,
            city
        ]):

            messages.error(
                request,
                'Please complete all required fields.'
            )

        else:

            with transaction.atomic():

                for row in rows:

                    product = Product.objects.select_for_update().get(
                        pk=row['product'].pk
                    )

                    if product.stock < row['quantity']:

                        messages.error(
                            request,
                            f'Not enough stock for {product.name}.'
                        )

                        return redirect('cart')

                order = Order.objects.create(
                    user=request.user,
                    full_name=full_name,
                    email=email,
                    phone=phone,
                    address=address,
                    city=city,
                    postal_code=postal,
                    total=total
                )

                for row in rows:

                    product = Product.objects.get(
                        pk=row['product'].pk
                    )

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        product_name=product.name,
                        price=product.price,
                        quantity=row['quantity']
                    )

                    product.stock -= row['quantity']

                    product.save(
                        update_fields=['stock']
                    )

            request.session['cart'] = {}

            messages.success(
                request,
                f'Your order #{order.pk} has been placed successfully.'
            )

            return redirect('orders')

    return render(
        request,
        'store/checkout.html',
        {
            'rows': rows,
            'total': total
        }
    )


@login_required
def order_history(request):

    orders = Order.objects.filter(
        user=request.user
    ).prefetch_related('items')

    return render(
        request,
        'store/orders.html',
        {
            'orders': orders
        }
    )


def register(request):

    if request.user.is_authenticated:
        return redirect('home')

    form = UserCreationForm(
        request.POST or None
    )

    if request.method == 'POST' and form.is_valid():

        user = form.save()

        login(request, user)

        messages.success(
            request,
            'Welcome to LUXORA. Your account is ready.'
        )

        return redirect('home')

    return render(
        request,
        'store/register.html',
        {
            'form': form
        }
    )
# Create your views here.
