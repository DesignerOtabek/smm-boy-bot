from aiogram.fsm.state import State, StatesGroup


class OrderFlow(StatesGroup):
    waiting_target = State()
    waiting_quantity = State()
    confirm_order = State()
    waiting_promo = State()


class TopUpFlow(StatesGroup):
    waiting_custom_amount = State()


class ManualReceiptFlow(StatesGroup):
    waiting_receipt = State()


class PromoFlow(StatesGroup):
    waiting_code = State()


class SupportFlow(StatesGroup):
    waiting_message = State()


class FragmentCheckFlow(StatesGroup):
    waiting_username = State()
