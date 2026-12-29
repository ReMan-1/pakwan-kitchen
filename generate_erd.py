import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

fig, ax = plt.subplots(1, 1, figsize=(22, 14))
ax.set_xlim(0, 100)
ax.set_ylim(0, 70)
ax.axis('off')
fig.patch.set_facecolor('white')
ax.set_facecolor('white')

entity_positions = {}

def draw_entity_box(x, y, width, height, title, fields, pk_fields, fk_fields):
    box = FancyBboxPatch((x, y), width, height,
                         boxstyle="round,pad=0.015",
                         facecolor='white',
                         edgecolor='#2c3e50',
                         linewidth=2.0,
                         alpha=0.98)
    ax.add_patch(box)
    
    title_box = FancyBboxPatch((x, y + height - 28), width, 28,
                               boxstyle="round,pad=0.015",
                               facecolor='#2c3e50',
                               edgecolor='#2c3e50',
                               linewidth=2,
                               alpha=0.95)
    ax.add_patch(title_box)
    
    ax.text(x + width/2, y + height - 14, title,
            ha='center', va='center', fontsize=10,
            fontweight='bold', color='white')
    
    y_pos = y + height - 40
    for field in fields:
        field_name = field.split(' ')[0]
        is_pk = field_name in pk_fields
        is_fk = field_name in fk_fields
        
        if is_pk:
            color = '#c0392b'
            weight = 'bold'
        elif is_fk:
            color = '#27ae60'
            weight = 'bold'
        else:
            color = '#2c3e50'
            weight = 'normal'
        
        ax.text(x + 5, y_pos, field,
                fontsize=7, color=color,
                va='top', fontweight=weight,
                family='monospace')
        y_pos -= 10.5

def draw_entity(name, fields, pk_fields, fk_fields, x, y, width=120, height=None):
    if height is None:
        height = len(fields) * 10.5 + 40
    
    draw_entity_box(x, y, width, height, name, fields, pk_fields, fk_fields)
    entity_positions[name] = (x + width/2, y + height/2)

def draw_line(x1, y1, x2, y2, label=""):
    ax.plot([x1, x2], [y1, y2], color='#2c3e50', linewidth=1.5, alpha=0.7)
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle='->', color='#2c3e50', lw=1.5))
    mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
    ax.text(mid_x + 2, mid_y + 1, label,
            fontsize=6.5, color='#2c3e50',
            ha='center', va='bottom',
            bbox=dict(boxstyle="round,pad=0.2", facecolor='white', edgecolor='none', alpha=0.8))

# ALL coordinates within x: 0-100, y: 0-70

# BRAND - top left
draw_entity('Brand',
    ['id [PK]', 'name', 'slug', 'tagline', 'description', 'image_url',
     'accent_color', 'is_active', 'sort_order'],
    pk_fields=['id'], fk_fields=[],
    x=5, y=50, width=130, height=160)

# CATEGORY - below brand
draw_entity('Category',
    ['id [PK]', 'name', 'slug', 'sort_order'],
    pk_fields=['id'], fk_fields=[],
    x=5, y=240, width=120, height=110)

# PRODUCT - center left
draw_entity('Product',
    ['id [PK]', 'brand_id [FK]', 'category_id [FK]', 'slug', 'name',
     'description', 'price', 'image_url', 'prep_minutes', 'is_veg',
     'is_available', 'is_featured', 'created_at'],
    pk_fields=['id'], fk_fields=['brand_id', 'category_id'],
    x=150, y=350, width=170, height=190)

# OPTIONGROUP - top middle
draw_entity('OptionGroup',
    ['id [PK]', 'name', 'is_required', 'min_select', 'max_select'],
    pk_fields=['id'], fk_fields=[],
    x=340, y=420, width=130, height=110)

# OPTION - top right area
draw_entity('Option',
    ['id [PK]', 'group_id [FK]', 'name', 'price_delta', 'is_default', 'sort_order'],
    pk_fields=['id'], fk_fields=['group_id'],
    x=490, y=420, width=140, height=120)

# REVIEW - bottom left
draw_entity('Review',
    ['id [PK]', 'product_id [FK]', 'user_id [FK]', 'rating', 'comment',
     'photo_url', 'is_approved', 'created_at'],
    pk_fields=['id'], fk_fields=['product_id', 'user_id'],
    x=150, y=100, width=160, height=140)

# USER - bottom left area
draw_entity('User',
    ['id [PK]', 'username', 'email', 'first_name', 'last_name', 'phone',
     'address', 'role', 'loyalty_points', 'loyalty_level', 'referral_code'],
    pk_fields=['id'], fk_fields=[],
    x=150, y=20, width=170, height=140)

# CUSTOMERADDRESS - bottom center left
draw_entity('CustomerAddress',
    ['id [PK]', 'user_id [FK]', 'label', 'name', 'phone', 'address',
     'is_default', 'latitude', 'longitude', 'created_at'],
    pk_fields=['id'], fk_fields=['user_id'],
    x=340, y=200, width=160, height=140)

# WISHLIST - bottom center
draw_entity('Wishlist',
    ['id [PK]', 'user_id [FK]', 'created_at', 'updated_at'],
    pk_fields=['id'], fk_fields=['user_id'],
    x=340, y=30, width=150, height=100)

# WISHLISTITEM - bottom center right
draw_entity('WishlistItem',
    ['id [PK]', 'wishlist_id [FK]', 'product_id [FK]', 'created_at'],
    pk_fields=['id'], fk_fields=['wishlist_id', 'product_id'],
    x=510, y=30, width=150, height=100)

# ORDER - center right
draw_entity('Order',
    ['id [PK]', 'user_id [FK]', 'customer_name', 'phone', 'delivery_address',
     'slot_id [FK]', 'subtotal', 'discount_amount', 'delivery_fee', 'total',
     'status', 'priority', 'order_type', 'notes', 'created_at'],
    pk_fields=['id'], fk_fields=['user_id', 'slot_id'],
    x=500, y=300, width=180, height=180)

# ORDERITEM - center right below order
draw_entity('OrderItem',
    ['id [PK]', 'order_id [FK]', 'product_id [FK]', 'product_name',
     'brand_name', 'unit_price', 'quantity', 'options_text', 'line_total'],
    pk_fields=['id'], fk_fields=['order_id', 'product_id'],
    x=700, y=320, width=170, height=160)

# PAYMENT - bottom right
draw_entity('Payment',
    ['id [PK]', 'order_id [FK]', 'method', 'status', 'amount',
     'provider_ref', 'transaction_id', 'paid_at', 'created_at'],
    pk_fields=['id'], fk_fields=['order_id'],
    x=700, y=140, width=160, height=130)

# PROMOTION - bottom center right
draw_entity('Promotion',
    ['id [PK]', 'code', 'name', 'description', 'discount_type',
     'discount_value', 'min_subtotal', 'max_discount', 'free_delivery',
     'usage_limit', 'times_used', 'valid_from', 'valid_to', 'is_active'],
    pk_fields=['id'], fk_fields=[],
    x=500, y=120, width=160, height=160)

# DELIVERYSLOT - top right area
draw_entity('DeliverySlot',
    ['id [PK]', 'date', 'start_time', 'end_time', 'capacity', 'is_active'],
    pk_fields=['id'], fk_fields=[],
    x=500, y=500, width=140, height=120)

# DELIVERY - middle right
draw_entity('Delivery',
    ['id [PK]', 'order_id [FK]', 'rider_id [FK]', 'status', 'assigned_at',
     'picked_up_at', 'delivered_at', 'rider_lat', 'rider_lon'],
    pk_fields=['id'], fk_fields=['order_id', 'rider_id'],
    x=700, y=280, width=150, height=130)

# CART - lower right
draw_entity('Cart',
    ['id [PK]', 'user_id [FK]', 'created_at', 'updated_at'],
    pk_fields=['id'], fk_fields=['user_id'],
    x=700, y=450, width=140, height=100)

# CARTITEM - lower right
draw_entity('CartItem',
    ['id [PK]', 'cart_id [FK]', 'product_id [FK]', 'quantity', 'created_at'],
    pk_fields=['id'], fk_fields=['cart_id', 'product_id'],
    x=870, y=450, width=140, height=120)

# CONTACTMESSAGE - top right area
draw_entity('ContactMessage',
    ['id [PK]', 'name', 'email', 'phone', 'subject', 'message',
     'is_handled', 'created_at'],
    pk_fields=['id'], fk_fields=[],
    x=500, y=640, width=150, height=140)

def draw_line(x1, y1, x2, y2, label=""):
    ax.plot([x1, x2], [y1, y2], color='#2c3e50', linewidth=1.5, alpha=0.7)
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle='->', color='#2c3e50', lw=1.5))
    mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
    ax.text(mid_x + 2, mid_y + 1, label,
            fontsize=6.5, color='#2c3e50',
            ha='center', va='bottom',
            bbox=dict(boxstyle="round,pad=0.2", facecolor='white', edgecolor='none', alpha=0.8))

# Draw relationships
draw_line(170, 480, 150, 530, "1:N")          # Brand -> Product
draw_line(110, 240, 150, 430, "1:N")         # Category -> Product
draw_line(240, 340, 520, 380, "1:N")         # Product -> OrderItem
draw_line(240, 300, 180, 240, "1:N")         # Product -> Review
draw_line(240, 340, 800, 450, "1:N")         # Product -> CartItem
draw_line(240, 340, 600, 30, "1:N")          # Product -> WishlistItem
draw_line(240, 20, 500, 280, "1:N")          # User -> Order
draw_line(240, 20, 180, 240, "1:N")          # User -> Review
draw_line(240, 20, 700, 280, "1:N")          # User -> Dispatch (Rider)
draw_line(240, 20, 380, 200, "1:N")          # User -> CustomerAddress
draw_line(240, 20, 415, 30, "1:1")           # User -> Wishlist
draw_line(240, 20, 700, 450, "1:1")          # User -> Cart
draw_line(460, 300, 580, 380, "1:N")         # Order -> OrderItem
draw_line(460, 300, 700, 220, "1:1")         # Order -> Payment
draw_line(580, 300, 700, 340, "1:1")         # Order -> Delivery
draw_line(540, 300, 620, 500, "N:1")         # Order -> DeliverySlot
draw_line(640, 320, 190, 340, "N:1")         # OrderItem -> Product
draw_line(700, 450, 830, 450, "1:N")         # Cart -> CartItem
draw_line(820, 450, 190, 360, "N:1")         # CartItem -> Product
draw_line(415, 30, 560, 30, "1:N")           # Wishlist -> WishlistItem
draw_line(550, 30, 190, 360, "N:1")          # WishlistItem -> Product
draw_line(410, 420, 510, 450, "1:N")         # OptionGroup -> Option

# Title
ax.text(50, 68, 'PAKWAN Multi-Brand Cloud Kitchen Platform', 
        ha='center', va='center', fontsize=22, fontweight='bold', color='#2c3e50')
ax.text(50, 64, 'Entity Relationship Diagram', 
        ha='center', va='center', fontsize=14, color='#7f8c8d')
ax.text(50, 60, f'Total Entities: {len(entity_positions)} | PK (Red) | FK (Green)',
        ha='center', va='center', fontsize=10, color='#7f8c8d')

plt.tight_layout()
plt.savefig('pakwan_erd_diagram.png', dpi=200, bbox_inches='tight', facecolor='white')
print("ERD diagram saved as pakwan_erd_diagram.png")
plt.show()