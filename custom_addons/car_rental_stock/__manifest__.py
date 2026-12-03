{
    'name': 'Car Rental - Stock Bridge',
    'version': '20.0.1.0.0',
    'category': 'Inventory',
    'summary': 'Rental accessories inventory tracking',
    'author': 'Tersom',
    'depends': ['car_rental', 'stock'],
    'data': [
        'views/car_rental_order_views.xml',
        'views/stock_picking_views.xml',
        'security/ir.access.csv',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
