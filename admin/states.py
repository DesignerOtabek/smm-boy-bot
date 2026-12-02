from aiogram.fsm.state import State, StatesGroup


class AdminStates(StatesGroup):
    search_user = State()
    search_order = State()
    adjust_balance = State()
    add_category = State()
    add_product = State()
    edit_product_price = State()
    quick_price_single = State()
    quick_price_stars = State()
    bulk_price_percent = State()
    edit_product_name = State()
    edit_product_qty = State()
    create_promo = State()
    edit_provider = State()
    import_smm_services = State()
    add_required_channel = State()
    add_admin = State()
    broadcast_message = State()
    edit_setting = State()
