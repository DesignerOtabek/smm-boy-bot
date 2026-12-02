from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from .models import Admin, Category, Product, PromoCode, ProviderConfig, RequiredChannel, Setting


async def _upsert_category(
    session: AsyncSession,
    slug: str,
    section_type: str,
    name: str,
    icon: str,
    description: str,
    sort_order: int,
) -> Category:
    cat = await session.scalar(select(Category).where(Category.slug == slug))
    if cat:
        cat.section_type = section_type
        cat.name = name
        cat.icon = icon
        cat.description = description
        cat.sort_order = sort_order
        cat.is_active = True
        await session.flush()
        return cat
    cat = Category(
        slug=slug,
        section_type=section_type,
        name=name,
        icon=icon,
        description=description,
        sort_order=sort_order,
        is_active=True,
    )
    session.add(cat)
    await session.flush()
    return cat


async def _ensure_product(
    session: AsyncSession,
    category: Category,
    provider: ProviderConfig | None,
    name: str,
    description: str,
    price: Decimal,
    price_unit: int = 1000,
    min_quantity: int = 100,
    max_quantity: int = 100000,
    input_label: str = "Havola (URL) ni kiriting",
    input_placeholder: str = "https://t.me/...",
    input_type: str = "url",
    delivery_type: str = "api",
    external_service_id: str | None = None,
    sort_order: int = 0,
) -> None:
    existing = await session.scalar(
        select(Product).where(Product.category_id == category.id, Product.name == name)
    )
    if existing:
        return
    session.add(
        Product(
            category_id=category.id,
            provider_id=provider.id if provider else None,
            name=name,
            description=description,
            price=price,
            price_unit=price_unit,
            min_quantity=min_quantity,
            max_quantity=max_quantity,
            input_label=input_label,
            input_placeholder=input_placeholder,
            input_type=input_type,
            delivery_type=delivery_type,
            external_service_id=external_service_id,
            sort_order=sort_order,
            is_active=True,
        )
    )


async def seed_initial_data(session: AsyncSession, settings: Settings) -> None:
    """Idempotently seed admins, settings, providers, categories, products, and promo codes."""

    # 1. Sync admins from .env
    for admin_tg_id in settings.admin_ids:
        existing_admin = await session.scalar(select(Admin).where(Admin.telegram_id == admin_tg_id))
        if not existing_admin:
            session.add(Admin(telegram_id=admin_tg_id, role="superadmin", is_active=True))

    # 2. Default runtime settings
    default_settings = {
        "maintenance_mode": ("false", "Texnik ishlar rejimi (true/false)"),
        "referral_bonus_uzs": (str(settings.referral_bonus_uzs), "Referal bonusi (so'm)"),
        "referral_min_order_uzs": (str(settings.referral_min_order_uzs), "Referal bonusi uchun minimal buyurtma (so'm)"),
        "min_topup_uzs": (str(settings.min_topup_uzs), "Minimal balans to'ldirish (so'm)"),
        "stars_to_uzs_rate": (str(settings.stars_to_uzs_rate), "1 Telegram Star kursi (so'm)"),
        "ton_to_uzs_rate": ("36000", "1 TON kursi (so'm)"),
        "manual_payment_card": (settings.manual_payment_card, "Qo'lda to'lov karta raqami"),
        "manual_payment_holder": (settings.manual_payment_holder, "Karta egasi nomi"),
        "manual_payment_phone": (settings.manual_payment_phone, "Kartaga ulangan raqam"),
        "support_username": (settings.support_username, "Qo'llab-quvvatlash username"),
        "force_subscribe": ("true", "Majburiy obuna rejimi (true/false)"),
        "promo_channel_url": ("https://t.me/smm_boy", "Promo-kodlar kanali havolasi"),
        "discussion_group_url": ("https://t.me/smm_boy_group", "Muhokama guruhi havolasi"),
    }
    for key, (val, desc) in default_settings.items():
        if not await session.get(Setting, key):
            session.add(Setting(key=key, value=val, description=desc))

    # 3. Provider configs
    provider_defs = [
        ("smm_main", "SMM Panel API v2 (Nakrutka)", "smm", settings.smm_api_url, settings.smm_api_key),
        ("tg_goods_main", "Telegram Goods API", "telegram_goods", settings.telegram_goods_api_url, settings.telegram_goods_api_key),
    ]
    provider_map: dict[str, ProviderConfig] = {}
    for code, name, ptype, url, key in provider_defs:
        prov = await session.scalar(select(ProviderConfig).where(ProviderConfig.code == code))
        if not prov:
            configured = bool(url.strip() and key.strip())
            prov = ProviderConfig(
                code=code,
                name=name,
                provider_type=ptype,
                api_url=url.strip(),
                api_key=key.strip(),
                is_active=configured,
                last_status="configured" if configured else "unconfigured",
            )
            session.add(prov)
            await session.flush()
        provider_map[code] = prov

    # 4. Seed / upgrade v9 PRO Uzbek SMM + Stars + Premium (1/3/6/12m) + Gifts catalog
    KNOWN_SEED_VERSIONS = (
        "v2_uz_smm",
        "v3_admin_ready",
        "v4_pro_clean",
        "v5_kafolatli_prices",
        "v6_views_reactions_bot",
        "v7_bot_subs_detail",
        "v8_gifts_pro",
        "v9_premium_1m",
    )
    seed_ver = await session.get(Setting, "catalog_seed_version")
    if not seed_ver or seed_ver.value not in KNOWN_SEED_VERSIONS:
        smm_prov = provider_map["smm_main"]
        tg_prov = provider_map["tg_goods_main"]

        # Disable legacy digital/games categories if upgrading an existing DB
        legacy_cats = (
            await session.scalars(select(Category).where(Category.section_type.in_(["digital", "games"])))
        ).all()
        for lc in legacy_cats:
            lc.is_active = False

        # ── A. Telegram SMM (Screenshot 2, 3, 4) ──────────────────────────
        tg_categories = [
            ("tg-group-chat", "smm_tg", "Guruh Obunachilari + ( Yozishma )", "💬", "Guruh uchun jonli yozishmali obunachilar", 1),
            ("tg-subs-best", "smm_tg", "Obunachilar - ( Kafolatli | Eng Zo'ri )", "👥", "Narxlar 1000 tasi uchun berilgan", 2),
            ("tg-subs-cheap", "smm_tg", "Obunachilar - ( Kafolatli | Arzon )", "👤", "Arzon va tezkor obunachilar (1000 tasi uchun)", 3),
            ("tg-views", "smm_tg", "Ko'rishlar - ( Prasmotr )", "👁", "Post va kanal ko'rishlari (1000 tasi uchun)", 4),
            ("tg-reactions", "smm_tg", "Tezkor Reaksiyalar", "🔥", "Narxlar 1000 tasi uchun berilgan", 5),
            ("tg-bot-start", "smm_tg", "Bot uchun - ( Obunachilar )", "🤖", "Telegram bot /start foydalanuvchilari", 6),
            ("tg-premium-subs", "smm_tg", "Premium Obunachilar - ( Kafolatli | Sifatli )", "⭐", "Telegram Premium obunachilar", 7),
            ("tg-boost", "smm_tg", "Boost - ( Kanalga/Guruhga )", "📣", "Kanal hikoyalarini ochish uchun Boost", 8),
            ("tg-uzbek-cheap", "smm_tg", "Ozbek Obunachilari ( Arzon )", "🇺🇿", "O'zbekistonlik real obunachilar", 9),
            ("tg-stories", "smm_tg", "Telegram Istorya Xizmatlari", "🔵", "Telegram Stories ko'rishlar va reaksiyalar", 10),
            ("tg-group-online", "smm_tg", "Guruh onlayn obunachilar", "🟢", "Guruhda doimiy onlayn ko'rinadigan obunachilar", 11),
        ]
        cat_objs: dict[str, Category] = {}
        for slug, sec, name, icon, desc, order in tg_categories:
            cat_objs[slug] = await _upsert_category(session, slug, sec, name, icon, desc, order)

        smm_delivery = "api" if smm_prov.is_active else "manual"

        # Screenshot 3 exact items under Obunachilar - (Kafolatli | Eng Zo'ri)
        subs_best_items = [
            ("Mix Obunachilar ( Delete Akkaunt )", Decimal("7000.00"), "101"),
            ("Obunachi ( 30 Kunlik | Super )", Decimal("4809.40"), "102"),
            ("Obunachi ( 90 Kunlik | Super )", Decimal("6483.26"), "103"),
            ("Obunachi ( 120 Kunlik | Super )", Decimal("3121.56"), "104"),
            ("Obunachi ( 180 Kunlik | Super )", Decimal("7242.03"), "105"),
            ("Obunachi ( 365 Kunlik | Super )", Decimal("7845.52"), "106"),
            ("Obunachi ( Bir Umrlik | Super )", Decimal("12278.14"), "107"),
        ]
        for idx, (pname, price, ext_id) in enumerate(subs_best_items, 1):
            await _ensure_product(
                session, cat_objs["tg-subs-best"], smm_prov, pname,
                "Narx 1 000 tasi uchun ko'rsatilgan.",
                price, 1000, 100, 50000,
                "Telegram kanal/guruh havolasi (https://t.me/...)", "https://t.me/kanalingiz", "url",
                smm_delivery, ext_id, idx,
            )

        # Screenshot 4 exact items under Tezkor Reaksiyalar
        reaction_items = [
            ("Reaksiyalar (👍🤩🎉🔥🥰👏❤️)", Decimal("303.19"), "201"),
            ("Salbiy reaksiyalar (👎😁😢💩🤮)", Decimal("303.19"), "202"),
            ("Tezkor reaksiya ( 👍❤️🔥😊🎉 )", Decimal("1872.94"), "203"),
            ("Tezkor reaksiya ( 😍❤️👌🐳🤡 )", Decimal("1872.94"), "204"),
            ("Tezkor reaksiya ( 👎🤮😱💩😢 )", Decimal("1664.83"), "205"),
            ("Reaksiya ( 👍 )", Decimal("303.19"), "206"),
            ("Reaksiya ( 👎 )", Decimal("3031.86"), "207"),
            ("Reaksiya ( 🔥 )", Decimal("303.19"), "208"),
            ("Reaksiya ( ❤️ )", Decimal("303.19"), "209"),
            ("Reaksiya ( 🤩 )", Decimal("303.19"), "210"),
            ("Reaksiya ( 🎉 )", Decimal("303.19"), "211"),
            ("Reaksiya ( 💩 )", Decimal("303.19"), "212"),
        ]
        for idx, (pname, price, ext_id) in enumerate(reaction_items, 1):
            await _ensure_product(
                session, cat_objs["tg-reactions"], smm_prov, pname,
                "Post reaksiyasi. Narx 1 000 tasi uchun berilgan.",
                price, 1000, 50, 100000,
                "Telegram post havolasi (https://t.me/kanal/123)", "https://t.me/kanal/123", "url",
                smm_delivery, ext_id, idx,
            )

        # Other Telegram categories
        tg_other_products = [
            ("tg-group-chat", "Guruh Yozishma Obunachilar", Decimal("19500.00"), "111", "https://t.me/guruh"),
            ("tg-subs-cheap", "Tezkor Arzon Obunachilar", Decimal("2900.00"), "112", "https://t.me/kanalingiz"),
            ("tg-views", "Oxirgi 1 Postga Ko'rish (Prasmotr)", Decimal("450.00"), "113", "https://t.me/kanal/123"),
            ("tg-views", "Oxirgi 5 Postga Avto Ko'rish", Decimal("1800.00"), "114", "https://t.me/kanalingiz"),
            ("tg-bot-start", "Bot Start Obunachilar (Ref/Start)", Decimal("14500.00"), "115", "https://t.me/Smm_boy_bot"),
            ("tg-premium-subs", "Telegram Premium Obunachilar (30 kun)", Decimal("42000.00"), "116", "https://t.me/kanalingiz"),
            ("tg-boost", "Telegram Kanal Boost (14 kun)", Decimal("85000.00"), "117", "https://t.me/kanalingiz"),
            ("tg-uzbek-cheap", "O'zbek Kanal Obunachilari", Decimal("18000.00"), "118", "https://t.me/kanalingiz"),
            ("tg-stories", "Telegram Story Ko'rishlar", Decimal("3200.00"), "119", "https://t.me/username/s/1"),
            ("tg-group-online", "Guruh Onlayn Obunachilar (24 soat)", Decimal("28000.00"), "120", "https://t.me/guruh"),
        ]
        for slug, pname, price, ext_id, placeholder in tg_other_products:
            await _ensure_product(
                session, cat_objs[slug], smm_prov, pname,
                "Narx 1 000 tasi uchun berilgan.",
                price, 1000, 100, 100000,
                "Telegram havola (URL)", placeholder, "url", smm_delivery, ext_id, 1,
            )

        # ── B. Instagram SMM (Screenshot 5) ───────────────────────────────
        ig_categories = [
            ("ig-subs-fast", "smm_ig", "Insta Obunachilari - ( Tezkor | Sifatli )", "👤", "Kafolatlangan Instagram obunachilar", 1),
            ("ig-subs-cheap", "smm_ig", "Insta Obunachilari - ( Arzon )", "👤", "Arzon Instagram obunachilar", 2),
            ("ig-views", "smm_ig", "Ko'rishlar ( Prasmotr )", "👁", "Reels va Video ko'rishlar", 3),
            ("ig-likes", "smm_ig", "Layklar ( Like )", "❤️", "Post va Reels layklari", 4),
            ("ig-reach", "smm_ig", "Axvat | Repost | Save", "📈", "Statistika, saqlash va repost", 5),
            ("ig-stories", "smm_ig", "Istoriya Xizmatlari", "👤", "Instagram Stories ko'rishlar", 6),
            ("ig-comments", "smm_ig", "Kommentariya | Like", "✉️", "Izohlar va izohlarga layk", 7),
        ]
        for slug, sec, name, icon, desc, order in ig_categories:
            cat_objs[slug] = await _upsert_category(session, slug, sec, name, icon, desc, order)

        ig_products = [
            ("ig-subs-fast", "Instagram Sifatli Obunachilar (30 kun kafolat)", Decimal("16500.00"), "301"),
            ("ig-subs-cheap", "Instagram Arzon Obunachilar", Decimal("7500.00"), "302"),
            ("ig-views", "Instagram Reels Ko'rishlar (Tezkor)", Decimal("650.00"), "303"),
            ("ig-likes", "Instagram Layklar (Tezkor)", Decimal("2400.00"), "304"),
            ("ig-reach", "Instagram Axvat + Save (Statistika)", Decimal("3200.00"), "305"),
            ("ig-stories", "Instagram Story Ko'rishlar", Decimal("2900.00"), "306"),
            ("ig-comments", "Instagram Jonli Kommentariya", Decimal("35000.00"), "307"),
        ]
        for slug, pname, price, ext_id in ig_products:
            await _ensure_product(
                session, cat_objs[slug], smm_prov, pname,
                "Narx 1 000 tasi uchun berilgan.",
                price, 1000, 100, 100000,
                "Instagram havola (https://instagram.com/...)", "https://instagram.com/username", "url", smm_delivery, ext_id, 1,
            )

        # ── C. TikTok SMM ─────────────────────────────────────────────────
        tt_categories = [
            ("tt-subs", "smm_tt", "TikTok Obunachilar", "👤", "TikTok profil obunachilari", 1),
            ("tt-views", "smm_tt", "TikTok Ko'rishlar (Prasmotr)", "👁", "TikTok video ko'rishlar", 2),
            ("tt-likes", "smm_tt", "TikTok Layklar & Repost", "❤️", "TikTok layk va ulashish", 3),
        ]
        for slug, sec, name, icon, desc, order in tt_categories:
            cat_objs[slug] = await _upsert_category(session, slug, sec, name, icon, desc, order)

        for slug, pname, price, ext_id in [
            ("tt-subs", "TikTok Obunachilar (Sifatli)", Decimal("18500.00"), "401"),
            ("tt-views", "TikTok Video Ko'rishlar (Tezkor)", Decimal("400.00"), "402"),
            ("tt-likes", "TikTok Layklar", Decimal("4500.00"), "403"),
        ]:
            await _ensure_product(
                session, cat_objs[slug], smm_prov, pname,
                "Narx 1 000 tasi uchun berilgan.",
                price, 1000, 100, 100000,
                "TikTok havola (https://tiktok.com/...)", "https://www.tiktok.com/@user", "url", smm_delivery, ext_id, 1,
            )

        # ── D. Uzbek Xizmatlar ────────────────────────────────────────────
        uz_cat = await _upsert_category(
            session, "uz-smm-real", "smm_uz", "O'zbek Jonli SMM Xizmatlar", "🇺🇿",
            "O'zbekistonlik foydalanuvchilardan obunachi, layk va ko'rishlar", 1,
        )
        for idx, (pname, price, ext_id) in enumerate([
            ("🇺🇿 O'zbek Telegram Kanal Obunachilari", Decimal("22000.00"), "501"),
            ("🇺🇿 O'zbek Instagram Obunachilari", Decimal("29000.00"), "502"),
            ("🇺🇿 O'zbek Instagram Layk & Komment", Decimal("18000.00"), "503"),
        ], 1):
            await _ensure_product(
                session, uz_cat, smm_prov, pname,
                "Narx 1 000 tasi uchun berilgan.",
                price, 1000, 100, 50000,
                "Kanal yoki profil havolasi (URL)", "https://t.me/kanalingiz", "url", smm_delivery, ext_id, idx,
            )

        # ── E. Fragment Stars / Premium / Gift / NFT ──────────────────────
        stars_cat = await _upsert_category(
            session, "tg-stars-fragment", "stars", "Telegram Stars (Fragment)", "⭐",
            "Fragment orqali rasmiy Telegram Stars xaridi", 1,
        )
        await _ensure_product(
            session, stars_cat, tg_prov,
            "⭐ Telegram Stars (Fragment orqali)",
            "1 dona Star narxi. Tezkor 50 - 25 000 Stars.",
            Decimal("260.00"), 1, 50, 25000,
            "Telegram username (@username)", "@username", "username",
            "api" if tg_prov.is_active else "manual", "tg_stars_auto", 1,
        )

        prem_cat = await _upsert_category(
            session, "tg-premium-fragment", "premium", "Telegram Premium (Fragment)", "💎",
            "Fragment orqali rasmiy Telegram Premium sovg'a obunalari", 1,
        )
        for idx, (pname, price, ext_id) in enumerate([
            ("💎 Telegram Premium — 3 Oylik (Fragment)", Decimal("165000.00"), "tg_prem_3m"),
            ("💎 Telegram Premium — 6 Oylik (Fragment)", Decimal("245000.00"), "tg_prem_6m"),
            ("💎 Telegram Premium — 12 Oylik (Fragment)", Decimal("430000.00"), "tg_prem_12m"),
        ], 1):
            await _ensure_product(
                session, prem_cat, tg_prov, pname,
                "Fragment orqali username ga rasmiy sovg'a ko'rinishida yuboriladi.",
                price, 1, 1, 1,
                "Telegram username (@username)", "@username", "username",
                "api" if tg_prov.is_active else "manual", ext_id, idx,
            )

        gift_cat = await _upsert_category(
            session, "tg-gifts-fragment", "gifts", "Telegram Gift (Fragment)", "🎁",
            "Telegram profillar uchun sovg'alar", 1,
        )
        for idx, (pname, price, ext_id) in enumerate([
            ("🎁 Telegram Gift — 25 Stars paketi", Decimal("7500.00"), "tg_gift_25"),
            ("🎀 Telegram Gift — 50 Stars paketi", Decimal("14500.00"), "tg_gift_50"),
            ("👑 Telegram Gift — 100 Stars VIP paketi", Decimal("28000.00"), "tg_gift_100"),
        ], 1):
            await _ensure_product(
                session, gift_cat, tg_prov, pname,
                "Sovg'a qabul qiluvchi Telegram username kiriting.",
                price, 1, 1, 10,
                "Qabul qiluvchi Telegram username (@username)", "@username", "username",
                "api" if tg_prov.is_active else "manual", ext_id, idx,
            )

    # Upgrade -> v4_pro_clean: native Stars (Profil + Post), Premium, 13 Gifts, no "Fragment" labels
    if not seed_ver or seed_ver.value not in KNOWN_SEED_VERSIONS[2:]:
        smm_prov_row = provider_map.get("smm_main")
        tg_prov_row = provider_map.get("tg_goods_main")

        if smm_prov_row and not smm_prov_row.is_active:
            all_api_prods = (
                await session.scalars(
                    select(Product).where(Product.provider_id == smm_prov_row.id, Product.delivery_type == "api")
                )
            ).all()
            for ap in all_api_prods:
                ap.delivery_type = "manual"

        # Deactivate legacy Fragment-named categories
        old_frag_cats = (
            await session.scalars(
                select(Category).where(
                    Category.slug.in_(
                        [
                            "tg-stars-fragment",
                            "tg-premium-fragment",
                            "tg-gifts-fragment",
                            "nft-fragment-gifts",
                            "nft-fragment-usernames",
                            "nft-fragment-numbers",
                        ]
                    )
                )
            )
        ).all()
        for ofc in old_frag_cats:
            ofc.is_active = False

        # Stars (Profilga + Postga) - 220 so'm / Star default
        stars_prof_cat = await _upsert_category(
            session, "tg-stars-profile", "stars", "Telegram Stars (Profilga)", "⭐",
            "Telegram profilingizga tezkor va arzon Stars yuborish", 1,
        )
        await _ensure_product(
            session, stars_prof_cat, tg_prov_row,
            "⭐ Telegram Stars (Profilga)",
            "Siz qanchalik ko'p Stars olsangiz, shunchalik afzalliklarga ega bo'lasiz!",
            Decimal("220.00"), 1, 50, 10000,
            "Qabul qiluvchi Telegram username (@username)", "@username", "username",
            "manual", "tg_stars_profile", 1,
        )

        stars_post_cat = await _upsert_category(
            session, "tg-stars-post", "stars", "Telegram Stars (Postga)", "📝",
            "Telegram kanal yoki guruh postiga Stars yuborish", 2,
        )
        await _ensure_product(
            session, stars_post_cat, tg_prov_row,
            "📝 Telegram Stars (Postga)",
            "Kanal yoki guruhdagi istalgan postga tezkor Stars reaksiyasi!",
            Decimal("220.00"), 1, 50, 10000,
            "Telegram post havolasi (https://t.me/kanal/123)", "https://t.me/kanal/123", "url",
            "manual", "tg_stars_post", 2,
        )

        # Telegram Premium (3 / 6 / 12 oylik)
        prem_clean_cat = await _upsert_category(
            session, "tg-premium-direct", "premium", "Telegram Premium", "💎",
            "Rasmiy Telegram Premium obunalari", 1,
        )
        for idx, (pname, price, ext_id) in enumerate([
            ("💎 Telegram Premium — 3 Oylik", Decimal("165000.00"), "tg_prem_3m"),
            ("💎 Telegram Premium — 6 Oylik", Decimal("245000.00"), "tg_prem_6m"),
            ("💎 Telegram Premium — 12 Oylik", Decimal("430000.00"), "tg_prem_12m"),
        ], 1):
            await _ensure_product(
                session, prem_clean_cat, tg_prov_row, pname,
                "Tanlangan @username ga rasmiy Telegram Premium sovg'a sifatida ulanadi.",
                price, 1, 1, 1,
                "Telegram username (@username)", "@username", "username",
                "manual", ext_id, idx,
            )

        # 13 ta Oddiy giftlar (exact Screenshot 3 grid)
        gift_clean_cat = await _upsert_category(
            session, "tg-gifts-direct", "gifts", "Oddiy giftlar", "🎁",
            "Telegram giftlarini arzon narxda va tezkor xarid qiling!", 1,
        )
        gift_items = [
            ("💝 15⭐", Decimal("3600.00"), "gift_heart_15"),
            ("🧸 15⭐", Decimal("3600.00"), "gift_bear_15"),
            ("🎁 25⭐", Decimal("6000.00"), "gift_box_25"),
            ("🌹 25⭐", Decimal("6000.00"), "gift_rose_25"),
            ("🎂 50⭐", Decimal("12000.00"), "gift_cake_50"),
            ("💐 50⭐", Decimal("12000.00"), "gift_bouquet_50"),
            ("🚀 50⭐", Decimal("12000.00"), "gift_rocket_50"),
            ("🍾 50⭐", Decimal("12000.00"), "gift_champagne_50"),
            ("🎀 50⭐", Decimal("12000.00"), "gift_ribbon_50"),
            ("🎄 50⭐", Decimal("12000.00"), "gift_tree_50"),
            ("🏆 100⭐", Decimal("23880.00"), "gift_trophy_100"),
            ("💍 100⭐", Decimal("23880.00"), "gift_ring_100"),
            ("💎 100⭐", Decimal("23880.00"), "gift_diamond_100"),
        ]
        for idx, (gname, gprice, gext) in enumerate(gift_items, 1):
            await _ensure_product(
                session, gift_clean_cat, tg_prov_row, gname,
                "Telegram sovg'asi. Qabul qiluvchi @username ga yuboriladi.",
                gprice, 1, 1, 1,
                "Qabul qiluvchi Telegram username (@username)", "@username", "username",
                "manual", gext, idx,
            )

        if seed_ver:
            seed_ver.value = "v4_pro_clean"
        else:
            seed_ver = Setting(key="catalog_seed_version", value="v4_pro_clean", description="Katalog versiyasi")
            session.add(seed_ver)
        await session.flush()

    # Upgrade -> v5_kafolatli_prices: remove Mix Obunachilar, set exact +2,000 so'm Kafolatli prices
    if not seed_ver or seed_ver.value not in KNOWN_SEED_VERSIONS[3:]:
        smm_prov_row = provider_map.get("smm_main")
        subs_best_cat = await session.scalar(select(Category).where(Category.slug == "tg-subs-best"))
        if subs_best_cat:
            old_subs = (
                await session.scalars(select(Product).where(Product.category_id == subs_best_cat.id))
            ).all()
            for os_prod in old_subs:
                os_prod.is_active = False

            kafolatli_items = [
                ("👥 Obunachilar ( ♻️ 30 kunlik )", Decimal("8000.00"), "kaf_30"),
                ("👥 Obunachilar ( ♻️ 60 kunlik )", Decimal("10000.00"), "kaf_60"),
                ("👥 Obunachilar ( ♻️ 90 kunlik )", Decimal("12000.00"), "kaf_90"),
                ("👥 Obunachilar ( ♻️ 120 kunlik )", Decimal("13000.00"), "kaf_120"),
                ("👥 Obunachilar ( ♻️ 180 kunlik )", Decimal("14000.00"), "kaf_180"),
                ("👥 Obunachilar ( ♻️ 365 kunlik )", Decimal("17000.00"), "kaf_365"),
                ("👥 Obunachilar ( ♻️ BezMinus )", Decimal("12000.00"), "kaf_bezminus"),
            ]
            for idx, (kname, kprice, kext) in enumerate(kafolatli_items, 1):
                existing = await session.scalar(
                    select(Product).where(
                        Product.category_id == subs_best_cat.id,
                        Product.external_service_id == kext,
                    )
                )
                if existing:
                    existing.name = kname
                    existing.price = kprice
                    existing.sort_order = idx
                    existing.is_active = True
                else:
                    session.add(
                        Product(
                            category_id=subs_best_cat.id,
                            provider_id=smm_prov_row.id if smm_prov_row else None,
                            name=kname,
                            description="Kafolatli Telegram obunachilar. Narx 1 000 tasi uchun berilgan.",
                            price=kprice,
                            price_unit=1000,
                            min_quantity=100,
                            max_quantity=50000,
                            input_label="Telegram kanal/guruh havolasi (https://t.me/...)",
                            input_placeholder="https://t.me/kanalingiz",
                            input_type="url",
                            delivery_type="manual",
                            external_service_id=kext,
                            sort_order=idx,
                            is_active=True,
                        )
                    )

        if seed_ver:
            seed_ver.value = "v5_kafolatli_prices"
        else:
            seed_ver = Setting(key="catalog_seed_version", value="v5_kafolatli_prices", description="Katalog versiyasi")
            session.add(seed_ver)
        await session.flush()

    # Upgrade -> v6_views_reactions_bot:
    # - Views: 1 ta Postga, Avto (Eski), Avto (Yangi) — no Target/Premium
    # - Reactions: mix + all individual reactions at 2,000 so'm
    # - Bot Subscribers: 3 items (no Bot glabal)
    # - Remove Guruh onlayn obunachilar
    if not seed_ver or seed_ver.value not in KNOWN_SEED_VERSIONS[4:]:
        smm_prov_row = provider_map.get("smm_main")

        # 1. Disable Guruh onlayn obunachilar
        online_cat = await session.scalar(select(Category).where(Category.slug == "tg-group-online"))
        if online_cat:
            online_cat.is_active = False

        # 2. Views (tg-views)
        views_cat = await session.scalar(select(Category).where(Category.slug == "tg-views"))
        if views_cat:
            for op in (await session.scalars(select(Product).where(Product.category_id == views_cat.id))).all():
                op.is_active = False
            views_items = [
                ("👀 Ko'rishlar - ( 1 ta Postga )", Decimal("1000.00"), "view_1post", "https://t.me/kanal/123"),
                ("👀 Avto ko'rishlar ( Eski postlarga )", Decimal("2500.00"), "view_auto_old", "https://t.me/kanalingiz"),
                ("👀 Avto ko'rishlar ( Yangi postlarga )", Decimal("2500.00"), "view_auto_new", "https://t.me/kanalingiz"),
            ]
            for idx, (vname, vprice, vext, vph) in enumerate(views_items, 1):
                ex = await session.scalar(
                    select(Product).where(Product.category_id == views_cat.id, Product.external_service_id == vext)
                )
                if ex:
                    ex.name, ex.price, ex.sort_order, ex.is_active = vname, vprice, idx, True
                else:
                    session.add(
                        Product(
                            category_id=views_cat.id,
                            provider_id=smm_prov_row.id if smm_prov_row else None,
                            name=vname,
                            description="Narx 1 000 tasi uchun berilgan.",
                            price=vprice,
                            price_unit=1000,
                            min_quantity=100,
                            max_quantity=100000,
                            input_label="Telegram havola (URL)",
                            input_placeholder=vph,
                            input_type="url",
                            delivery_type="manual",
                            external_service_id=vext,
                            sort_order=idx,
                            is_active=True,
                        )
                    )

        # 3. Reactions (tg-reactions) — all mix + individual at 2,000 so'm
        react_cat = await session.scalar(select(Category).where(Category.slug == "tg-reactions"))
        if react_cat:
            for op in (await session.scalars(select(Product).where(Product.category_id == react_cat.id))).all():
                op.is_active = False
            react_items = [
                ("👍🤩🎉🔥🥰👏❤️ Ijobiy Reaksiyalar", Decimal("2000.00"), "react_pos"),
                ("👎😁😢💩🤮 Salbiy Reaksiyalar", Decimal("2000.00"), "react_neg"),
                ("👍❤️🔥😊🎉 Tezkor Reaksiya (1)", Decimal("2000.00"), "react_fast1"),
                ("😍❤️👌🐳🤡 Tezkor Reaksiya (2)", Decimal("2000.00"), "react_fast2"),
                ("👎🤮😱💩😢 Tezkor Reaksiya (3)", Decimal("2000.00"), "react_fast3"),
                ("Reaksiya ( 👍 )", Decimal("2000.00"), "react_like"),
                ("Reaksiya ( 👎 )", Decimal("2000.00"), "react_dislike"),
                ("Reaksiya ( ❤️ )", Decimal("2000.00"), "react_heart"),
                ("Reaksiya ( 🔥 )", Decimal("2000.00"), "react_fire"),
                ("Reaksiya ( 🤩 )", Decimal("2000.00"), "react_star"),
                ("Reaksiya ( 🎉 )", Decimal("2000.00"), "react_party"),
                ("Reaksiya ( 🥰 )", Decimal("2000.00"), "react_love"),
                ("Reaksiya ( 👏 )", Decimal("2000.00"), "react_clap"),
                ("Reaksiya ( 😁 )", Decimal("2000.00"), "react_grin"),
                ("Reaksiya ( 😢 )", Decimal("2000.00"), "react_cry"),
                ("Reaksiya ( 💩 )", Decimal("2000.00"), "react_poop"),
                ("Reaksiya ( 🤮 )", Decimal("2000.00"), "react_vomit"),
            ]
            for idx, (rname, rprice, rext) in enumerate(react_items, 1):
                ex = await session.scalar(
                    select(Product).where(Product.category_id == react_cat.id, Product.external_service_id == rext)
                )
                if ex:
                    ex.name, ex.price, ex.sort_order, ex.is_active = rname, rprice, idx, True
                else:
                    session.add(
                        Product(
                            category_id=react_cat.id,
                            provider_id=smm_prov_row.id if smm_prov_row else None,
                            name=rname,
                            description="Post reaksiyasi. Narx 1 000 tasi uchun berilgan.",
                            price=rprice,
                            price_unit=1000,
                            min_quantity=50,
                            max_quantity=100000,
                            input_label="Telegram post havolasi (https://t.me/kanal/123)",
                            input_placeholder="https://t.me/kanal/123",
                            input_type="url",
                            delivery_type="manual",
                            external_service_id=rext,
                            sort_order=idx,
                            is_active=True,
                        )
                    )

        # 4. Bot subscribers (tg-bot-start) — 3 items, NO Bot glabal
        bot_cat = await session.scalar(select(Category).where(Category.slug == "tg-bot-start"))
        if bot_cat:
            for op in (await session.scalars(select(Product).where(Product.category_id == bot_cat.id))).all():
                op.is_active = False
            bot_items = [
                ("👥 Botga Obunachilar", Decimal("14500.00"), "bot_subs"),
                ("⭐ Botga Premium ( Obunachilar )", Decimal("32000.00"), "bot_prem"),
                ("💎 Obunachi ( 📍 Turli Davlatlar )", Decimal("18000.00"), "bot_countries"),
            ]
            for idx, (bname, bprice, bext) in enumerate(bot_items, 1):
                ex = await session.scalar(
                    select(Product).where(Product.category_id == bot_cat.id, Product.external_service_id == bext)
                )
                if ex:
                    ex.name, ex.price, ex.sort_order, ex.is_active = bname, bprice, idx, True
                else:
                    session.add(
                        Product(
                            category_id=bot_cat.id,
                            provider_id=smm_prov_row.id if smm_prov_row else None,
                            name=bname,
                            description="Botga /start obunachilar. Narx 1 000 tasi uchun berilgan.",
                            price=bprice,
                            price_unit=1000,
                            min_quantity=100,
                            max_quantity=50000,
                            input_label="Telegram bot havolasi (https://t.me/bot)",
                            input_placeholder="https://t.me/smm_boy_app",
                            input_type="url",
                            delivery_type="manual",
                            external_service_id=bext,
                            sort_order=idx,
                            is_active=True,
                        )
                    )

        if seed_ver:
            seed_ver.value = "v6_views_reactions_bot"
        else:
            seed_ver = Setting(key="catalog_seed_version", value="v6_views_reactions_bot", description="Katalog versiyasi")
            session.add(seed_ver)
        await session.flush()

    # Upgrade -> v7_bot_subs_detail:
    # Bot uchun -> 3 submenu items:
    # 1) 👥 Botga Obunachilar (14,500 so'm)
    # 2) ⭐ Botga Premium ( Obunachilar ): 30d 53,000 / 90d 63,000 / 365d 93,000 (+3,000)
    # 3) 💎 Obunachi ( 📍 Turli Davlatlar ): 11 countries at 13,000 so'm (+3,000)
    if not seed_ver or seed_ver.value not in KNOWN_SEED_VERSIONS[5:]:
        smm_prov_row = provider_map.get("smm_main")

        # Keep only 👥 Botga Obunachilar inside tg-bot-start
        bot_cat = await session.scalar(select(Category).where(Category.slug == "tg-bot-start"))
        if bot_cat:
            for op in (await session.scalars(select(Product).where(Product.category_id == bot_cat.id))).all():
                if op.external_service_id == "bot_subs":
                    op.name = "👥 Botga Obunachilar"
                    op.price = Decimal("14500.00")
                    op.sort_order = 1
                    op.is_active = True
                else:
                    op.is_active = False

        # Sub-category 1: ⭐ Botga Premium ( Obunachilar )
        bot_prem_cat = await _upsert_category(
            session,
            "tg-bot-premium",
            "smm_tg_bot",
            "Botga Premium ( Obunachilar )",
            "⭐",
            "Botga Telegram Premium obunachilar (30/90/365 kunlik). Narx 1 000 tasi uchun.",
            1,
        )
        for op in (await session.scalars(select(Product).where(Product.category_id == bot_prem_cat.id))).all():
            op.is_active = False
        prem_bot_items = [
            ("⭐ PM Obunachi ( 30 kunlik )", Decimal("53000.00"), "bot_pm_30"),
            ("⭐ PM Obunachi ( 90 kunlik )", Decimal("63000.00"), "bot_pm_90"),
            ("⭐ PM Obunachi ( 365 kunlik )", Decimal("93000.00"), "bot_pm_365"),
        ]
        for idx, (pname, pprice, pext) in enumerate(prem_bot_items, 1):
            ex = await session.scalar(
                select(Product).where(Product.category_id == bot_prem_cat.id, Product.external_service_id == pext)
            )
            if ex:
                ex.name, ex.price, ex.sort_order, ex.is_active = pname, pprice, idx, True
            else:
                session.add(
                    Product(
                        category_id=bot_prem_cat.id,
                        provider_id=smm_prov_row.id if smm_prov_row else None,
                        name=pname,
                        description="Botga Telegram Premium obunachilar. Narx 1 000 tasi uchun berilgan.",
                        price=pprice,
                        price_unit=1000,
                        min_quantity=100,
                        max_quantity=50000,
                        input_label="Telegram bot havolasi (https://t.me/bot)",
                        input_placeholder="https://t.me/smm_boy_app",
                        input_type="url",
                        delivery_type="manual",
                        external_service_id=pext,
                        sort_order=idx,
                        is_active=True,
                    )
                )

        # Sub-category 2: 💎 Obunachi ( 📍 Turli Davlatlar ) — 11 countries at 13,000 so'm
        bot_country_cat = await _upsert_category(
            session,
            "tg-bot-countries",
            "smm_tg_bot",
            "Obunachi ( 📍 Turli Davlatlar )",
            "💎",
            "Turli davlatlardan botga /start obunachilar. Narx 1 000 tasi uchun.",
            2,
        )
        for op in (await session.scalars(select(Product).where(Product.category_id == bot_country_cat.id))).all():
            op.is_active = False
        country_items = [
            ("🌐 Obunachi ( 🇸🇦 Arab )", Decimal("13000.00"), "bot_c_arab"),
            ("🌐 Obunachi ( 🇮🇳 Hind )", Decimal("13000.00"), "bot_c_hind"),
            ("🌐 Obunachi ( 🇷🇺 Rossiya )", Decimal("13000.00"), "bot_c_ru"),
            ("🌐 Obunachi ( 🇺🇸 USA )", Decimal("13000.00"), "bot_c_usa"),
            ("🌐 Obunachi ( 🇨🇳 Xitoy )", Decimal("13000.00"), "bot_c_cn"),
            ("🌐 Obunachi ( 🇮🇩 Indozya )", Decimal("13000.00"), "bot_c_id"),
            ("🌐 Obunachi ( 🇮🇱 Isroil )", Decimal("13000.00"), "bot_c_il"),
            ("🌐 Obunachi ( 🇹🇷 Turkiya )", Decimal("13000.00"), "bot_c_tr"),
            ("🌐 Obunachi ( 🇩🇪 German )", Decimal("13000.00"), "bot_c_de"),
            ("🌐 Obunachi ( 🇺🇦 Ukraina )", Decimal("13000.00"), "bot_c_ua"),
            ("🌐 Obunachi ( 🇮🇹 Italiya )", Decimal("13000.00"), "bot_c_it"),
        ]
        for idx, (cname, cprice, cext) in enumerate(country_items, 1):
            ex = await session.scalar(
                select(Product).where(Product.category_id == bot_country_cat.id, Product.external_service_id == cext)
            )
            if ex:
                ex.name, ex.price, ex.sort_order, ex.is_active = cname, cprice, idx, True
            else:
                session.add(
                    Product(
                        category_id=bot_country_cat.id,
                        provider_id=smm_prov_row.id if smm_prov_row else None,
                        name=cname,
                        description="Turli davlatlardan botga /start obunachilar. Narx 1 000 tasi uchun berilgan.",
                        price=cprice,
                        price_unit=1000,
                        min_quantity=100,
                        max_quantity=50000,
                        input_label="Telegram bot havolasi (https://t.me/bot)",
                        input_placeholder="https://t.me/smm_boy_app",
                        input_type="url",
                        delivery_type="manual",
                        external_service_id=cext,
                        sort_order=idx,
                        is_active=True,
                    )
                )

        if seed_ver:
            seed_ver.value = "v7_bot_subs_detail"
        else:
            seed_ver = Setting(key="catalog_seed_version", value="v7_bot_subs_detail", description="Katalog versiyasi")
            session.add(seed_ver)
        await session.flush()

    # Upgrade -> v8_gifts_pro:
    # - Disable ALL legacy/duplicate categories (tg-gifts-fragment, tg-premium-fragment, tg-stars-fragment, tg-group-online, etc.)
    # - Ensure tg-gifts-direct has clean emoji + label + stars + price for all 13 Oddiy giftlar
    if not seed_ver or seed_ver.value not in KNOWN_SEED_VERSIONS[6:]:
        tg_prov_row = provider_map.get("tg_goods_main")
        legacy_slugs = [
            "tg-stars-fast",
            "tg-stars-fragment",
            "tg-premium-fragment",
            "tg-gifts-premium",
            "tg-gifts-fragment",
            "tg-nft-collectibles",
            "nft-fragment-gifts",
            "nft-fragment-usernames",
            "nft-fragment-numbers",
            "tg-group-online",
        ]
        legacy_rows = (await session.scalars(select(Category).where(Category.slug.in_(legacy_slugs)))).all()
        for lc in legacy_rows:
            lc.is_active = False

        gift_clean_cat = await _upsert_category(
            session,
            "tg-gifts-direct",
            "gifts",
            "Oddiy giftlar",
            "🎁",
            "Telegram giftlarini arzon narxda va tezkor xarid qiling!",
            1,
        )
        for op in (await session.scalars(select(Product).where(Product.category_id == gift_clean_cat.id))).all():
            op.is_active = False

        gift_pro_items = [
            ("💝 15⭐", "Yurak (15⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("3600.00"), "gift_heart_15"),
            ("🧸 15⭐", "Ayiqcha (15⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("3600.00"), "gift_bear_15"),
            ("🎁 25⭐", "Sovg'a qutisi (25⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("6000.00"), "gift_box_25"),
            ("🌹 25⭐", "Atirgul (25⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("6000.00"), "gift_rose_25"),
            ("🎂 50⭐", "Tort (50⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("12000.00"), "gift_cake_50"),
            ("💐 50⭐", "Guldasta (50⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("12000.00"), "gift_bouquet_50"),
            ("🚀 50⭐", "Raketa (50⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("12000.00"), "gift_rocket_50"),
            ("🍾 50⭐", "Shampan (50⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("12000.00"), "gift_champagne_50"),
            ("🎀 50⭐", "Tasma (50⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("12000.00"), "gift_ribbon_50"),
            ("🎄 50⭐", "Archa (50⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("12000.00"), "gift_tree_50"),
            ("🏆 100⭐", "Kubok (100⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("23880.00"), "gift_trophy_100"),
            ("💍 100⭐", "Uzuk (100⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("23880.00"), "gift_ring_100"),
            ("💎 100⭐", "Olmos (100⭐) Telegram sovg'asi. Qabul qiluvchiga yuboriladi.", Decimal("23880.00"), "gift_diamond_100"),
        ]
        for idx, (gname, gdesc, gprice, gext) in enumerate(gift_pro_items, 1):
            ex = await session.scalar(
                select(Product).where(Product.category_id == gift_clean_cat.id, Product.external_service_id == gext)
            )
            if ex:
                ex.name = gname
                ex.description = gdesc
                ex.price = gprice
                ex.sort_order = idx
                ex.is_active = True
            else:
                session.add(
                    Product(
                        category_id=gift_clean_cat.id,
                        provider_id=tg_prov_row.id if tg_prov_row else None,
                        name=gname,
                        description=gdesc,
                        price=gprice,
                        price_unit=1,
                        min_quantity=1,
                        max_quantity=1,
                        input_label="Qabul qiluvchi Telegram username (@username)",
                        input_placeholder="@username",
                        input_type="username",
                        delivery_type="manual",
                        external_service_id=gext,
                        sort_order=idx,
                        is_active=True,
                    )
                )

        if seed_ver:
            seed_ver.value = "v8_gifts_pro"
        else:
            seed_ver = Setting(key="catalog_seed_version", value="v8_gifts_pro", description="Katalog versiyasi")
            session.add(seed_ver)
        await session.flush()

    # Upgrade -> v9_premium_1m:
    # Add 1 Oylik Telegram Premium (60,000 so'm) + clean PRO naming for 1/3/6/12 Oylik
    if not seed_ver or seed_ver.value != "v9_premium_1m":
        tg_prov_row = provider_map.get("tg_goods_main")
        prem_cat = await _upsert_category(
            session,
            "tg-premium-direct",
            "premium",
            "Telegram Premium",
            "💎",
            "Rasmiy Telegram Premium obunalari",
            1,
        )
        for op in (await session.scalars(select(Product).where(Product.category_id == prem_cat.id))).all():
            op.is_active = False

        prem_items = [
            ("💎 1 Oylik", Decimal("60000.00"), "tg_prem_1m"),
            ("💎 3 Oylik", Decimal("165000.00"), "tg_prem_3m"),
            ("💎 6 Oylik", Decimal("245000.00"), "tg_prem_6m"),
            ("💎 12 Oylik", Decimal("430000.00"), "tg_prem_12m"),
        ]
        for idx, (pname, pprice, pext) in enumerate(prem_items, 1):
            ex = await session.scalar(
                select(Product).where(Product.category_id == prem_cat.id, Product.external_service_id == pext)
            )
            if ex:
                ex.name = pname
                ex.description = "Rasmiy Telegram Premium obunasi."
                ex.price = pprice
                ex.sort_order = idx
                ex.is_active = True
            else:
                session.add(
                    Product(
                        category_id=prem_cat.id,
                        provider_id=tg_prov_row.id if tg_prov_row else None,
                        name=pname,
                        description="Rasmiy Telegram Premium obunasi.",
                        price=pprice,
                        price_unit=1,
                        min_quantity=1,
                        max_quantity=1,
                        input_label="Telegram username (@username)",
                        input_placeholder="@username",
                        input_type="username",
                        delivery_type="manual",
                        external_service_id=pext,
                        sort_order=idx,
                        is_active=True,
                    )
                )

        if seed_ver:
            seed_ver.value = "v9_premium_1m"
        else:
            seed_ver = Setting(key="catalog_seed_version", value="v9_premium_1m", description="Katalog versiyasi")
            session.add(seed_ver)
        await session.flush()

    # 5. Seed mandatory channels (@smm_boy & @smm_boy_group)
    existing_ch = await session.scalar(select(RequiredChannel.id).limit(1))
    if not existing_ch:
        session.add_all(
            [
                RequiredChannel(
                    chat_identifier="@smm_boy",
                    title="📢 NEWS CHANNEL (@smm_boy)",
                    invite_url="https://t.me/smm_boy",
                    is_active=True,
                ),
                RequiredChannel(
                    chat_identifier="@smm_boy_group",
                    title="💬 DISCUSSION GROUP (@smm_boy_group)",
                    invite_url="https://t.me/smm_boy_group",
                    is_active=True,
                ),
            ]
        )

    # 6. Sample Promo Codes
    sample_promos = [
        ("SMMBOY10", "percent", Decimal("10.00"), 500, Decimal("10000.00")),
        ("BONUS5000", "balance", Decimal("5000.00"), 200, Decimal("0.00")),
    ]
    for code, dtype, val, max_uses, min_order in sample_promos:
        if not await session.scalar(select(PromoCode).where(PromoCode.code == code)):
            session.add(
                PromoCode(
                    code=code,
                    discount_type=dtype,
                    value=val,
                    max_uses=max_uses,
                    min_order_amount=min_order,
                    is_active=True,
                )
            )

    await session.commit()
