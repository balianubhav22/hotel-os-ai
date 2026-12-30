from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import (
    AIAgent,
    AIKnowledgeDocument,
    AutomationWorkflow,
    BanquetHall,
    Employee,
    EventBooking,
    EventEnquiry,
    EventPackage,
    Expense,
    Guest,
    GuestFeedback,
    GuestServiceRequest,
    HotelProfile,
    HotelSettings,
    HousekeepingTask,
    IntegrationConfig,
    InventoryCategory,
    InventoryItem,
    MaintenanceAsset,
    MaintenanceTicket,
    MenuCategory,
    MenuItem,
    Payment,
    Permission,
    QRCode,
    Recipe,
    RecipeIngredient,
    RestaurantSettings,
    RestaurantTable,
    Role,
    Room,
    RoomType,
    StaffShift,
    Supplier,
    TaxConfiguration,
)
from app.security import generate_secure_token, hash_password
from app.services.ai_workforce import AGENT_DEFINITIONS
from app.services.bookings import create_reservation_atomic, perform_check_in
from app.services.integrations import DEFAULT_INTEGRATIONS
from app.services.restaurant import create_restaurant_order, post_order_to_guest_folio
from app.services.tax_billing import money

PERMISSION_CATALOG = [
    ("dashboard.view", "overview", "View main hotel dashboard and KPIs"),
    ("rooms.view", "hotel", "View room grid and configurations"),
    ("rooms.manage", "hotel", "Create/edit rooms, room types and rates"),
    ("reservations.view", "hotel", "View reservations and calendar"),
    ("reservations.manage", "hotel", "Create, modify, cancel reservations"),
    ("reception.operate", "hotel", "Check-in, check-out, folio, room transfers"),
    ("guests.view", "hotel", "View guest directory and preferences"),
    ("guests.id_access", "hotel", "View/verify sensitive guest identity documents"),
    ("housekeeping.view", "hotel", "View housekeeping queue and rooms"),
    ("housekeeping.operate", "hotel", "Update cleaning status and complete checklists"),
    ("housekeeping.inspect", "hotel", "Inspect and approve cleaned rooms"),
    ("maintenance.view", "hotel", "View maintenance tickets and assets"),
    ("maintenance.operate", "hotel", "Create/resolve maintenance tickets"),
    ("pos.operate", "restaurant", "Create POS orders, billing and room service"),
    ("kds.operate", "restaurant", "Operate Kitchen Display System statuses"),
    ("menu.manage", "restaurant", "Manage menu categories, items, tables and recipes"),
    ("banquet.view", "banquet", "View banquet enquiries, calendar and packages"),
    ("banquet.manage", "banquet", "Create bookings, quotations and event expenses"),
    ("inventory.view", "inventory", "View inventory stock levels and alerts"),
    ("inventory.manage", "inventory", "Manage stock movements, suppliers and purchase orders"),
    ("finance.view", "finance", "View invoices, payments, expenses and settlements"),
    ("finance.manage", "finance", "Record payments, refunds, expenses, GST & reconciliation"),
    ("reports.view", "finance", "View and export hotel reports and analytics"),
    ("staff.view", "staff", "View staff roster, shifts and attendance"),
    ("staff.manage", "staff", "Manage employees, roles, shifts and tasks"),
    ("ai.use", "ai", "Chat with AI workforce agents"),
    ("ai.configure", "ai", "Configure AI providers, knowledge base and escalations"),
    ("settings.manage", "settings", "Modify hotel profile, taxes, integrations and QR codes"),
]

ROLE_MATRIX = {
    "Hotel Owner": [p[0] for p in PERMISSION_CATALOG],
    "General Manager": [p[0] for p in PERMISSION_CATALOG if p[0] != "settings.manage"] + ["settings.manage"],
    "Receptionist": [
        "dashboard.view", "rooms.view", "reservations.view", "reservations.manage",
        "reception.operate", "guests.view", "guests.id_access", "housekeeping.view",
        "maintenance.view", "maintenance.operate", "pos.operate", "banquet.view",
        "ai.use",
    ],
    "Restaurant Manager": [
        "dashboard.view", "pos.operate", "kds.operate", "menu.manage",
        "inventory.view", "inventory.manage", "reports.view", "ai.use",
    ],
    "Cashier": ["dashboard.view", "pos.operate", "finance.view", "ai.use"],
    "Chef": ["kds.operate", "menu.manage", "inventory.view", "maintenance.operate"],
    "Waiter": ["pos.operate", "kds.operate"],
    "Housekeeping Supervisor": [
        "dashboard.view", "rooms.view", "housekeeping.view", "housekeeping.operate",
        "housekeeping.inspect", "maintenance.view", "maintenance.operate", "staff.view",
    ],
    "Housekeeping Staff": ["housekeeping.view", "housekeeping.operate", "maintenance.operate"],
    "Maintenance Staff": ["rooms.view", "maintenance.view", "maintenance.operate"],
    "Accountant": ["dashboard.view", "finance.view", "finance.manage", "reports.view", "banquet.view", "inventory.view", "ai.use"],
}

DEFAULT_STAFF = [
    ("EMP-001", "Harpreet Singh Gill", "owner@hotelsurya.in", "owner", "HotelOS@2026", "+91-9876543210", "Management", "Hotel Owner"),
    ("EMP-002", "Ananya Sharma", "gm@hotelsurya.in", "manager", "Mgr@2026", "+91-9876543211", "Management", "General Manager"),
    ("EMP-003", "Simran Kaur Bedi", "reception@hotelsurya.in", "reception", "Recep@2026", "+91-9876543212", "Front Office", "Receptionist"),
    ("EMP-004", "Chef Vikram Mehta", "chef@hotelsurya.in", "chef", "Chef@2026", "+91-9876543213", "Kitchen", "Chef"),
    ("EMP-005", "Rajesh Verma", "restaurant@hotelsurya.in", "restaurant", "Rest@2026", "+91-9876543214", "F&B", "Restaurant Manager"),
    ("EMP-006", "Pooja Rani", "hk.supervisor@hotelsurya.in", "hksup", "House@2026", "+91-9876543215", "Housekeeping", "Housekeeping Supervisor"),
    ("EMP-007", "Sunita Devi", "hk.staff@hotelsurya.in", "hk", "House@2026", "+91-9876543216", "Housekeeping", "Housekeeping Staff"),
    ("EMP-008", "Kuldeep Singh", "maintenance@hotelsurya.in", "maint", "Maint@2026", "+91-9876543217", "Engineering", "Maintenance Staff"),
    ("EMP-009", "Neha Kapoor", "accounts@hotelsurya.in", "accountant", "Acct@2026", "+91-9876543218", "Finance", "Accountant"),
]


def seed_database(db: Session) -> dict:
    created = False

    # 1. Permissions & 11 Roles
    perm_map = {}
    for code, module, desc in PERMISSION_CATALOG:
        p = db.execute(select(Permission).where(Permission.code == code)).scalar_one_or_none()
        if not p:
            p = Permission(code=code, module=module, description=desc)
            db.add(p)
            db.flush()
            created = True
        perm_map[code] = p

    role_map = {}
    for rname, codes in ROLE_MATRIX.items():
        r = db.execute(select(Role).where(Role.name == rname)).scalar_one_or_none()
        if not r:
            r = Role(name=rname, description=f"{rname} role for HOTEL OS AI", is_system=True)
            r.permissions = [perm_map[c] for c in codes if c in perm_map]
            db.add(r)
            db.flush()
            created = True
        role_map[rname] = r

    # 2. Hotel Profile & Settings
    if not db.execute(select(HotelProfile)).scalars().first():
        db.add(
            HotelProfile(
                name="Hotel Surya Heritage",
                legal_name="Surya Heritage Hospitality Pvt. Ltd.",
                tagline="Boutique stay, Saffron Courtyard dining & Darbar banquet in the heart of Amritsar",
                phone="+91-183-2550100",
                email="stay@hotelsurya.in",
                website="https://hotelsurya.in",
                address_line1="42 Mall Road, Near Ranjit Avenue",
                city="Amritsar",
                state="Punjab",
                postal_code="143001",
                country="India",
                gstin="03AABCS1429B1Z5",
                pan="AABCS1429B",
                check_in_time="13:00",
                check_out_time="11:00",
                directions="12 km from Sri Guru Ram Dass Jee International Airport; 2.8 km from Amritsar Junction Railway Station; 3.5 km from Sri Harmandir Sahib (Golden Temple).",
                policies="Standard check-in 1:00 PM, check-out 11:00 AM. Valid government photo ID (Aadhaar/Passport/Driving License/Voter ID) is mandatory for all adult guests. Foreign nationals require passport & Form C registration. Free cancellation up to 24 hours before arrival.",
            )
        )
        created = True

    if not db.execute(select(HotelSettings)).scalars().first():
        db.add(
            HotelSettings(
                currency="INR",
                timezone="Asia/Kolkata",
                default_language="en",
                supported_languages=["en", "hi", "pa"],
                booking_hold_minutes=30,
                require_room_inspection=True,
                auto_assign_housekeeping=True,
                auto_deduct_inventory=True,
                business_hours={
                    "reception": "24x7",
                    "restaurant": "07:00 - 23:00",
                    "banquet_office": "10:00 - 20:00",
                },
            )
        )

    # 3. GST Tax Configurations (configurable slabs — zero hardcoded billing rates!)
    taxes = [
        ("ROOM_STD_12", "Room Tariff GST (up to ₹7,500)", "room", "996311", Decimal("0"), Decimal("7500"), Decimal("6.00"), Decimal("6.00"), Decimal("12.00")),
        ("ROOM_LUX_18", "Room Tariff GST (above ₹7,500)", "room", "996311", Decimal("7500.01"), None, Decimal("9.00"), Decimal("9.00"), Decimal("18.00")),
        ("REST_5", "Restaurant GST (5%)", "restaurant", "996331", Decimal("0"), None, Decimal("2.50"), Decimal("2.50"), Decimal("5.00")),
        ("BANQUET_18", "Banquet & Catering GST (18%)", "banquet", "996334", Decimal("0"), None, Decimal("9.00"), Decimal("9.00"), Decimal("18.00")),
        ("SERVICE_18", "Hotel Add-on Services GST (18%)", "service", "996311", Decimal("0"), None, Decimal("9.00"), Decimal("9.00"), Decimal("18.00")),
    ]
    for code, name, applies_to, hsn, lo, hi, cgst, sgst, igst in taxes:
        if not db.execute(select(TaxConfiguration).where(TaxConfiguration.code == code)).scalar_one_or_none():
            db.add(
                TaxConfiguration(
                    code=code, name=name, applies_to=applies_to, hsn_sac=hsn,
                    min_amount=lo, max_amount=hi, cgst_rate=cgst, sgst_rate=sgst, igst_rate=igst,
                )
            )

    # 4. Staff Accounts
    owner_emp = None
    for code, full_name, email, username, pw, phone, dept, rname in DEFAULT_STAFF:
        emp = db.execute(select(Employee).where(Employee.username == username)).scalar_one_or_none()
        if not emp:
            emp = Employee(
                employee_code=code,
                full_name=full_name,
                email=email,
                username=username,
                phone=phone,
                department=dept,
                password_hash=hash_password(pw),
                is_active=True,
                preferred_language="en",
            )
            emp.roles = [role_map[rname]]
            db.add(emp)
            db.flush()
            created = True
        if username == "owner":
            owner_emp = emp

    # 5. Room Types & 18 Rooms (up to 20 rooms property)
    rt_defs = [
        ("DLX", "Deluxe Room", "Cozy queen room with city view, rainfall shower & high-speed Wi-Fi", "Queen", 2, Decimal("3200"), Decimal("3800"), Decimal("4100"), 260, ["Wi-Fi", "AC", "Smart TV", "Tea Kettle", "Work Desk"]),
        ("SUP", "Super Deluxe King", "Spacious king bedroom with balcony seating & breakfast option", "King", 3, Decimal("4400"), Decimal("5200"), Decimal("5600"), 340, ["Wi-Fi", "AC", "Balcony", "Mini Fridge", "Smart TV"]),
        ("FAM", "Family Suite", "Two connecting queen zones ideal for families visiting Amritsar", "Double Queen", 4, Decimal("6200"), Decimal("7100"), Decimal("7400"), 480, ["Wi-Fi", "AC", "Sofa Lounge", "Mini Fridge", "2 Bathrooms"]),
        ("HRT", "Heritage Suite", "Signature corner suite with living area & complimentary evening chai", "King", 3, Decimal("8200"), Decimal("9400"), Decimal("9900"), 620, ["Wi-Fi", "AC", "Living Room", "Bathtub", "Smart TV", "Breakfast"]),
    ]
    rt_map = {}
    for code, name, desc, bed, occ, base, wknd, seas, sqft, am in rt_defs:
        rt = db.execute(select(RoomType).where(RoomType.code == code)).scalar_one_or_none()
        if not rt:
            rt = RoomType(
                code=code, name=name, description=desc, bed_type=bed,
                max_occupancy=occ, base_rate=base, weekend_rate=wknd,
                seasonal_rate=seas, area_sqft=sqft, amenities=am,
            )
            db.add(rt)
            db.flush()
        rt_map[code] = rt

    room_plan = [
        ("101", "DLX", 1), ("102", "DLX", 1), ("103", "DLX", 1), ("104", "SUP", 1), ("105", "SUP", 1), ("106", "FAM", 1),
        ("201", "DLX", 2), ("202", "DLX", 2), ("203", "SUP", 2), ("204", "SUP", 2), ("205", "FAM", 2), ("206", "FAM", 2),
        ("301", "SUP", 3), ("302", "SUP", 3), ("303", "FAM", 3), ("304", "HRT", 3), ("305", "HRT", 3), ("306", "HRT", 3),
    ]
    room_map = {}
    for rnum, rcode, floor in room_plan:
        rm = db.execute(select(Room).where(Room.room_number == rnum)).scalar_one_or_none()
        if not rm:
            rt = rt_map[rcode]
            rm = Room(
                room_number=rnum,
                room_type_id=rt.id,
                floor=floor,
                bed_type=rt.bed_type,
                max_occupancy=rt.max_occupancy,
                base_rate=rt.base_rate,
                weekend_rate=rt.weekend_rate,
                seasonal_rate=rt.seasonal_rate,
                amenities=rt.amenities,
                status="maintenance" if rnum == "103" else ("dirty" if rnum == "202" else "available"),
                notes="AC gas refill scheduled" if rnum == "103" else "",
            )
            db.add(rm)
            db.flush()
        room_map[rnum] = rm

    # 6. Restaurant Settings, Tables, Categories, Menu Items
    if not db.execute(select(RestaurantSettings)).scalars().first():
        db.add(RestaurantSettings(fssai_number="12124400001928"))

    tables = []
    for idx in range(1, 9):
        tnum = f"T{idx}"
        t = db.execute(select(RestaurantTable).where(RestaurantTable.table_number == tnum)).scalar_one_or_none()
        if not t:
            t = RestaurantTable(
                table_number=tnum,
                section="Courtyard" if idx <= 4 else "Indoor AC",
                capacity=4 if idx <= 6 else 6,
                status="available",
            )
            db.add(t)
            db.flush()
        tables.append(t)

    cats_def = [
        ("Starters", "स्टार्टर्स", "ਸਟਾਰਟਰ", 1),
        ("Main Course", "मुख्य भोजन", "ਮੁੱਖ ਖਾਣਾ", 2),
        ("Breads & Rice", "रोटी और चावल", "ਰੋਟੀ ਅਤੇ ਚਾਵਲ", 3),
        ("Beverages", "पेय पदार्थ", "ਪੀਣ ਵਾਲੇ ਪਦਾਰਥ", 4),
        ("Desserts", "मिठाइयाँ", "ਮਿਠਾਈਆਂ", 5),
    ]
    cat_map = {}
    for name, hi, pa, order in cats_def:
        c = db.execute(select(MenuCategory).where(MenuCategory.name == name)).scalar_one_or_none()
        if not c:
            c = MenuCategory(name=name, name_hi=hi, name_pa=pa, sort_order=order)
            db.add(c)
            db.flush()
        cat_map[name] = c

    menu_defs = [
        ("Starters", "Paneer Tikka Amritsari", "पनीर टिक्का", "ਪਨੀਰ ਟਿੱਕਾ", "Char-grilled cottage cheese in spiced yogurt", Decimal("320"), True, 18),
        ("Starters", "Crispy Corn Salt & Pepper", "क्रिस्पी कॉर्न", "ਕ੍ਰਿਸਪੀ ਕੋਰਨ", "Golden tossed sweet corn with bell peppers", Decimal("240"), True, 12),
        ("Starters", "Tandoori Murgh Half", "तंदूरी मुर्ग", "ਤੰਦੂਰੀ ਮੁਰਗ", "Clay-oven roasted chicken with mint chutney", Decimal("420"), False, 22),
        ("Main Course", "Dal Makhani Heritage", "दाल मखनी", "ਦਾਲ ਮੱਖਣੀ", "Slow-simmered black lentils with white butter", Decimal("340"), True, 15),
        ("Main Course", "Paneer Butter Masala", "पनीर बटर मसाला", "ਪਨੀਰ ਬਟਰ ਮਸਾਲਾ", "Rich tomato-cashew gravy with fresh malai paneer", Decimal("360"), True, 16),
        ("Main Course", "Kadai Paneer", "कड़ाही पनीर", "ਕੜਾਹੀ ਪਨੀਰ", "Bell peppers & cottage cheese in freshly ground spices", Decimal("350"), True, 16),
        ("Main Course", "Butter Chicken", "बटर चिकन", "ਬਟਰ ਚਿਕਨ", "Signature velvety tomato makhani chicken", Decimal("460"), False, 20),
        ("Main Course", "Amritsari Chole", "अमृतसरी छोले", "ਅੰਮ੍ਰਿਤਸਰੀ ਛੋਲੇ", "Authentic tangy chickpeas tempered with ginger", Decimal("280"), True, 14),
        ("Breads & Rice", "Amritsari Kulcha (2 pcs)", "अमृतसरी कुलचा", "ਅੰਮ੍ਰਿਤਸਰੀ ਕੁਲਚਾ", "Stuffed crispy tandoori kulcha with butter", Decimal("180"), True, 12),
        ("Breads & Rice", "Garlic Butter Naan", "गार्लिक नान", "ਗਾਰਲਿਕ ਨਾਨ", "Soft tandoori naan brushed with roasted garlic butter", Decimal("90"), True, 8),
        ("Breads & Rice", "Jeera Basmati Rice", "जीरा राइस", "ਜੀਰਾ ਚਾਵਲ", "Aged basmati tempered with cumin & ghee", Decimal("210"), True, 10),
        ("Breads & Rice", "Veg Dum Biryani", "वेज दम बिरयानी", "ਵੈਜ ਦਮ ਬਿਰਯਾਨੀ", "Aromatic saffron rice layered with spiced vegetables", Decimal("340"), True, 20),
        ("Beverages", "Amritsari Peda Lassi", "पेड़ा लस्सी", "ਪੇੜਾ ਲੱਸੀ", "Thick churned sweet yogurt topped with malai", Decimal("140"), True, 5),
        ("Beverages", "Masala Chai", "मसाला चाय", "ਮਸਾਲਾ ਚਾਹ", "Freshly brewed cardamom & ginger tea", Decimal("70"), True, 6),
        ("Beverages", "Fresh Lime Soda", "फ्रेश लाइम सोडा", "ਫਰੈਸ਼ ਲਾਈਮ ਸੋਡਾ", "Sweet/salted sparkling lime refresher", Decimal("110"), True, 4),
        ("Desserts", "Warm Gulab Jamun (2 pcs)", "गुलाब जामुन", "ਗੁਲਾਬ ਜਾਮੁਨ", "Khoya dumplings soaked in rose-cardamom syrup", Decimal("160"), True, 6),
        ("Desserts", "Phirni Matka", "फिरनी", "ਫਿਰਨੀ", "Chilled saffron rice pudding in earthen pot", Decimal("180"), True, 5),
    ]
    menu_map = {}
    for cname, name, hi, pa, desc, price, veg, prep in menu_defs:
        mi = db.execute(select(MenuItem).where(MenuItem.name == name)).scalar_one_or_none()
        if not mi:
            mi = MenuItem(
                category_id=cat_map[cname].id, name=name, name_hi=hi, name_pa=pa,
                description=desc, price=price, is_veg=veg, prep_time_minutes=prep,
            )
            db.add(mi)
            db.flush()
        menu_map[name] = mi

    # 7. Banquet Hall, Packages, Sample Enquiry & Confirmed Booking
    hall = db.execute(select(BanquetHall).where(BanquetHall.name == "Darbar Hall")).scalar_one_or_none()
    if not hall:
        hall = BanquetHall(
            name="Darbar Hall",
            description="Pillar-free grand indoor banquet hall suited for weddings, receptions, corporate seminars & family functions.",
            capacity_seated=200,
            capacity_floating=320,
            base_rental_half_day=Decimal("38000.00"),
            base_rental_full_day=Decimal("68000.00"),
            seating_configurations=["Round Table", "Theatre", "Classroom", "Cluster", "Wedding Stage"],
            facilities=["Central AC", "Bridal Suite", "Stage Lighting", "Acoustic Wall", "Valet Parking", "Power Backup"],
            time_slots=["morning", "evening", "full_day"],
        )
        db.add(hall)
        db.flush()

    pkg_defs = [
        ("Silver Celebration", "Ideal for birthdays, anniversaries & kitty parties", Decimal("850"), 40, "2 Starters, 3 Main Course, Dal, Rice, Breads, 1 Dessert, Welcome Drink"),
        ("Royal Punjabi Feast", "Signature wedding & reception buffet with live counters", Decimal("1350"), 80, "4 Starters, Live Kulcha/Chaat Counter, 4 Mains, Biryani, 2 Desserts, Lassi Bar"),
        ("Corporate Seminar Plan", "Conference seating with tea breaks & executive lunch", Decimal("950"), 25, "AM/PM Chai-Snacks, Buffet Lunch, Projector & Audio Setup"),
    ]
    pkg_map = {}
    for name, desc, ppp, min_g, summary in pkg_defs:
        p = db.execute(select(EventPackage).where(EventPackage.name == name)).scalar_one_or_none()
        if not p:
            p = EventPackage(name=name, description=desc, price_per_person=ppp, min_guests=min_g, menu_summary=summary)
            db.add(p)
            db.flush()
        pkg_map[name] = p

    if not db.execute(select(EventBooking)).scalars().first():
        ev_date = date.today() + timedelta(days=12)
        catering = money(Decimal("1350") * 150)
        addons = Decimal("27000.00")
        rental = Decimal("68000.00")
        tax = money((catering + addons + rental) * Decimal("0.18"))
        eb = EventBooking(
            booking_number="EVT-2612-0001",
            hall_id=hall.id,
            package_id=pkg_map["Royal Punjabi Feast"].id,
            client_name="Manpreet Kaur Ahluwalia",
            client_phone="+91-9815012345",
            client_email="manpreet.a@example.in",
            event_type="Wedding Reception",
            event_date=ev_date,
            time_slot="evening",
            guest_count=150,
            seating_style="Round Table",
            include_decoration=True,
            include_dj=True,
            hall_rental=rental,
            catering_total=catering,
            addons_total=addons,
            tax_amount=tax,
            grand_total=money(rental + catering + addons + tax),
            advance_paid=Decimal("100000.00"),
            status="confirmed",
            notes="Vegetarian Punjabi main course requested; stage entry floral arch.",
        )
        db.add(eb)

    if not db.execute(select(EventEnquiry)).scalars().first():
        db.add(
            EventEnquiry(
                enquiry_number="ENQ-2612-0001",
                contact_name="Rohit Bansal",
                contact_phone="+91-9888099880",
                contact_email="rohit@bansalagro.in",
                event_type="Corporate Seminar",
                preferred_date=date.today() + timedelta(days=20),
                time_slot="morning",
                expected_guests=60,
                package_id=pkg_map["Corporate Seminar Plan"].id,
                budget=Decimal("110000.00"),
                status="quoted",
                notes="Needs projector, cordless mics and South Indian breakfast welcome.",
            )
        )

    # 8. Inventory, Suppliers, Recipes
    sup_defs = [
        ("Punjab Fresh Dairy", "Ramesh Chander", "+91-9814011122", "03AADFP1111A1Z1", 1, "Dairy & Paneer"),
        ("Amritsar Agro Staples", "Gurpreet Singh", "+91-9814022233", "03AAECA2222B1Z2", 3, "Dry Groceries"),
        ("CleanPro Hospitality", "Sonia Jain", "+91-9814033344", "03AABCC3333C1Z3", 4, "Housekeeping Supplies"),
    ]
    sup_map = {}
    for name, cp, ph, gstin, lt, cat in sup_defs:
        s = db.execute(select(Supplier).where(Supplier.name == name)).scalar_one_or_none()
        if not s:
            s = Supplier(name=name, contact_person=cp, phone=ph, gstin=gstin, lead_time_days=lt, category=cat)
            db.add(s)
            db.flush()
        sup_map[name] = s

    icats = {}
    for cname in ("Food Ingredients", "Beverages", "Housekeeping", "Toiletries", "Linen"):
        ic = db.execute(select(InventoryCategory).where(InventoryCategory.name == cname)).scalar_one_or_none()
        if not ic:
            ic = InventoryCategory(name=cname)
            db.add(ic)
            db.flush()
        icats[cname] = ic

    inv_defs = [
        ("INV-PAN", "Fresh Malai Paneer", "Food Ingredients", "Punjab Fresh Dairy", "Kitchen Cold Room", "kg", Decimal("18.5"), Decimal("6"), Decimal("20"), Decimal("360")),
        ("INV-BUT", "White Butter", "Food Ingredients", "Punjab Fresh Dairy", "Kitchen Cold Room", "kg", Decimal("4.2"), Decimal("5"), Decimal("12"), Decimal("520")),  # intentionally low-stock alert!
        ("INV-RICE", "Aged Basmati Rice", "Food Ingredients", "Amritsar Agro Staples", "Dry Store", "kg", Decimal("62"), Decimal("20"), Decimal("50"), Decimal("125")),
        ("INV-DAL", "Whole Black Urad Dal", "Food Ingredients", "Amritsar Agro Staples", "Dry Store", "kg", Decimal("24"), Decimal("10"), Decimal("30"), Decimal("140")),
        ("INV-MILK", "Full Cream Milk", "Beverages", "Punjab Fresh Dairy", "Kitchen Cold Room", "litre", Decimal("30"), Decimal("15"), Decimal("40"), Decimal("66")),
        ("INV-TOWEL", "Bath Towels (550 GSM)", "Linen", "CleanPro Hospitality", "Linen Room", "pcs", Decimal("48"), Decimal("20"), Decimal("40"), Decimal("420")),
        ("INV-SOAP", "Guest Herbal Soap Kit", "Toiletries", "CleanPro Hospitality", "HK Store", "kits", Decimal("28"), Decimal("35"), Decimal("100"), Decimal("45")),  # intentionally low-stock alert!
    ]
    inv_map = {}
    for sku, name, cat_n, sup_n, loc, unit, cur, ro_lvl, ro_qty, cost in inv_defs:
        it = db.execute(select(InventoryItem).where(InventoryItem.sku == sku)).scalar_one_or_none()
        if not it:
            it = InventoryItem(
                sku=sku, name=name, category_id=icats[cat_n].id, supplier_id=sup_map[sup_n].id,
                location=loc, unit=unit, current_stock=cur, reorder_level=ro_lvl,
                reorder_quantity=ro_qty, unit_cost=cost,
            )
            db.add(it)
            db.flush()
        inv_map[sku] = it

    # Connect Paneer Butter Masala & Dal Makhani recipes to inventory
    pbm = menu_map.get("Paneer Butter Masala")
    if pbm and not db.execute(select(Recipe).where(Recipe.menu_item_id == pbm.id)).scalar_one_or_none():
        rec = Recipe(menu_item_id=pbm.id, notes="Standard 280g portion")
        db.add(rec)
        db.flush()
        db.add(RecipeIngredient(recipe_id=rec.id, inventory_item_id=inv_map["INV-PAN"].id, quantity_per_serving=Decimal("0.200")))
        db.add(RecipeIngredient(recipe_id=rec.id, inventory_item_id=inv_map["INV-BUT"].id, quantity_per_serving=Decimal("0.040")))

    dm = menu_map.get("Dal Makhani Heritage")
    if dm and not db.execute(select(Recipe).where(Recipe.menu_item_id == dm.id)).scalar_one_or_none():
        rec2 = Recipe(menu_item_id=dm.id, notes="Slow-cooked makhani portion")
        db.add(rec2)
        db.flush()
        db.add(RecipeIngredient(recipe_id=rec2.id, inventory_item_id=inv_map["INV-DAL"].id, quantity_per_serving=Decimal("0.120")))
        db.add(RecipeIngredient(recipe_id=rec2.id, inventory_item_id=inv_map["INV-BUT"].id, quantity_per_serving=Decimal("0.050")))

    # 9. Automation Workflows
    wf_defs = [
        ("wf_checkout", "Checkout Orchestration", "guest.checked_out", "Close folio, generate invoice, notify housekeeping, schedule guest feedback request", [
            {"type": "notify", "title": "Housekeeping Required", "message": "Room(s) {rooms} checked out ({reservation_number}). Cleaning task assigned.", "target_role": "Housekeeping Supervisor", "severity": "warning"},
            {"type": "schedule_feedback", "delay_hours": 2},
        ]),
        ("wf_rest_order", "New Restaurant Order Dispatch", "restaurant.order_created", "Notify kitchen display & floor staff when an order arrives", [
            {"type": "notify", "title": "New KOT Received", "message": "Order {order_number} ({order_type}) worth ₹{total:.2f} sent to kitchen.", "target_role": "Chef", "severity": "info"},
        ]),
        ("wf_banquet_enq", "Banquet Enquiry Follow-Up", "banquet.enquiry_created", "Notify manager & schedule follow-up reminder for new event leads", [
            {"type": "notify", "title": "New Banquet Lead", "message": "Enquiry {enquiry_number} for {event_type} ({guest_count} guests) on {event_date}.", "target_role": "General Manager", "severity": "info"},
            {"type": "schedule_followup", "delay_hours": 24},
        ]),
        ("wf_low_stock", "Low Inventory Reorder Alert", "inventory.low_stock", "Flag low inventory items and suggest reorder quantities for approval", [
            {"type": "flag_reorder"},
        ]),
    ]
    for code, name, trig, desc, acts in wf_defs:
        if not db.execute(select(AutomationWorkflow).where(AutomationWorkflow.code == code)).scalar_one_or_none():
            db.add(AutomationWorkflow(code=code, name=name, trigger_event=trig, description=desc, actions=acts))

    # 10. AI Agents, Knowledge Base, Integrations
    for adef in AGENT_DEFINITIONS:
        if not db.execute(select(AIAgent).where(AIAgent.slug == adef["slug"])).scalar_one_or_none():
            db.add(AIAgent(**adef))

    if not db.execute(select(AIKnowledgeDocument)).scalars().first():
        db.add_all([
            AIKnowledgeDocument(
                title="Check-in, ID & Foreign Guest Policy",
                category="policy",
                language="en",
                content="Check-in starts at 1:00 PM and check-out is 11:00 AM. Early check-in is ₹700 subject to availability. Late check-out is ₹500/hour. All Indian adult guests must provide Aadhaar, Passport, Voter ID or Driving License. Foreign nationals must present a valid passport and visa for Form C submission.",
            ),
            AIKnowledgeDocument(
                title="Golden Temple & Local Transport Guide",
                category="concierge",
                language="en",
                content="Sri Harmandir Sahib (Golden Temple) is 3.5 km away (~12 minutes by cab). Wagah Border ceremony departures are arranged daily at 2:30 PM from reception.",
            ),
            AIKnowledgeDocument(
                title="होटल जानकारी एवं समय",
                category="policy",
                language="hi",
                content="चेक-इन समय दोपहर 1:00 बजे और चेक-आउट सुबह 11:00 बजे है। सैफ्रॉन कोर्टयार्ड रेस्टोरेंट सुबह 7:00 से रात 11:00 बजे तक खुला रहता है।",
            ),
        ])

    for integ in DEFAULT_INTEGRATIONS:
        if not db.execute(select(IntegrationConfig).where(IntegrationConfig.provider_key == integ["provider_key"])).scalar_one_or_none():
            db.add(
                IntegrationConfig(
                    provider_key=integ["provider_key"],
                    display_name=integ["display_name"],
                    mode="adapter_only",
                    config_json=integ["config_json"],
                    is_enabled=False,
                    last_status_message=integ["status"],
                )
            )

    # 11. Maintenance Assets & Initial Ticket
    if not db.execute(select(MaintenanceAsset)).scalars().first():
        ac103 = MaintenanceAsset(
            name="Split AC 1.5T - Room 103",
            category="ac",
            location="Room 103",
            serial_number="DAIKIN-103-IND",
            status="maintenance",
            next_service_due=date.today() + timedelta(days=5),
        )
        gen = MaintenanceAsset(
            name="DG Backup Generator 125 kVA",
            category="electrical",
            location="Utility Yard",
            serial_number="KIR-DG-125",
            status="operational",
            next_service_due=date.today() + timedelta(days=30),
        )
        db.add_all([ac103, gen])
        db.flush()
        db.add(
            MaintenanceTicket(
                ticket_number="MNT-2612-0001",
                title="Room 103 AC cooling weak",
                description="Refrigerant pressure low; gas refill scheduled with vendor.",
                category="ac",
                room_id=room_map["103"].id,
                asset_id=ac103.id,
                priority="high",
                status="in_progress",
            )
        )

    # 12. Sample Housekeeping Task for Dirty Room 202
    if not db.execute(select(HousekeepingTask)).scalars().first():
        db.add(
            HousekeepingTask(
                room_id=room_map["202"].id,
                task_type="checkout_clean",
                priority="high",
                status="pending",
                checklist=[
                    {"item": "Change bed linen & pillow covers", "done": False},
                    {"item": "Sanitize bathroom & refill toiletries", "done": False},
                    {"item": "Vacuum carpet & wipe balcony glass", "done": False},
                ],
                notes="Guest departed early morning",
            )
        )

    # 13. Seed Real Guests, Active Checked-In Reservations, Restaurant Order (posted to folio!) & Expenses
    if not db.execute(select(Guest)).scalars().first():
        g1 = Guest(full_name="Arjun Malhotra", phone="+91-9811122233", email="arjun.m@example.in", city="New Delhi", state="Delhi", nationality="India", whatsapp_opt_in=True, vip_tier="gold")
        g2 = Guest(full_name="Gurleen Kaur Sandhu", phone="+91-9872233344", email="gurleen@example.in", city="Ludhiana", state="Punjab", nationality="India", whatsapp_opt_in=True)
        g3 = Guest(full_name="Elena Rossi", phone="+39-3401234567", email="elena.rossi@example.eu", city="Milan", state="Overseas", nationality="Italy", is_foreign_national=True, c_form_required=True, c_form_status="pending")
        g4 = Guest(full_name="Rohan Deshmukh", phone="+91-9820044455", email="rohan.d@example.in", city="Pune", state="Maharashtra", nationality="India")
        db.add_all([g1, g2, g3, g4])
        db.flush()

        today = date.today()
        r1 = create_reservation_atomic(
            db, guest_id=g1.id, room_ids=[room_map["204"].id],
            check_in_date=today - timedelta(days=1), check_out_date=today + timedelta(days=2),
            num_adults=2, source="online", idempotency_key="seed-res-204", actor=owner_emp,
        )
        perform_check_in(db, r1.id, id_verified=True, deposit_amount=Decimal("5000.00"), deposit_method="upi", actor=owner_emp)

        r2 = create_reservation_atomic(
            db, guest_id=g2.id, room_ids=[room_map["304"].id],
            check_in_date=today, check_out_date=today + timedelta(days=3),
            num_adults=2, source="phone", idempotency_key="seed-res-304", actor=owner_emp,
        )
        perform_check_in(db, r2.id, id_verified=True, deposit_amount=Decimal("10000.00"), deposit_method="razorpay", actor=owner_emp)

        # Upcoming arrival today
        create_reservation_atomic(
            db, guest_id=g3.id, room_ids=[room_map["305"].id],
            check_in_date=today, check_out_date=today + timedelta(days=4),
            num_adults=1, source="online", special_requests="Vegetarian breakfast; airport pickup",
            idempotency_key="seed-res-305", actor=owner_emp,
        )

        # Future reservation
        create_reservation_atomic(
            db, guest_id=g4.id, room_ids=[room_map["106"].id],
            check_in_date=today + timedelta(days=2), check_out_date=today + timedelta(days=5),
            num_adults=4, source="advance", idempotency_key="seed-res-106", actor=owner_emp,
        )

        # Real Room Service Order linked to Room 204 & posted to guest folio!
        rs_order = create_restaurant_order(
            db,
            order_type="room_service",
            room_id=room_map["204"].id,
            items_input=[
                {"menu_item_id": menu_map["Paneer Butter Masala"].id, "quantity": 1},
                {"menu_item_id": menu_map["Dal Makhani Heritage"].id, "quantity": 1},
                {"menu_item_id": menu_map["Garlic Butter Naan"].id, "quantity": 2},
            ],
            guest_name=g1.full_name,
            instructions="Less spicy please",
            source="pos",
            post_to_room_folio=True,
            idempotency_key="seed-ord-204",
            actor=owner_emp,
        )
        rs_order.status = "preparing"

        # Active dine-in order for KDS visibility
        create_restaurant_order(
            db,
            order_type="dine_in",
            table_id=tables[1].id,
            items_input=[
                {"menu_item_id": menu_map["Amritsari Kulcha (2 pcs)"].id, "quantity": 2},
                {"menu_item_id": menu_map["Amritsari Peda Lassi"].id, "quantity": 2},
            ],
            guest_name="Walk-in Table T2",
            source="pos",
            idempotency_key="seed-ord-t2",
            actor=owner_emp,
        )

        # Expenses & Feedback & Sample QR Service Request
        db.add_all([
            Expense(category="Utilities", vendor="PSPCL Electricity", description="Monthly hotel electricity bill", amount=Decimal("38400.00"), payment_method="bank_transfer", expense_date=today - timedelta(days=2)),
            Expense(category="Groceries", vendor="Punjab Fresh Dairy", description="Weekly paneer, milk & butter supply", amount=Decimal("12650.00"), payment_method="upi", expense_date=today - timedelta(days=1)),
            Expense(category="Laundry", vendor="Sparkle Linen Care", description="Bath towel & bedsheet laundering", amount=Decimal("4200.00"), payment_method="cash", expense_date=today),
            GuestFeedback(guest_id=g1.id, room_number="204", source="qr_portal", rating=5, category="hospitality", comment="Warm welcome and delicious Dal Makhani!"),
            GuestServiceRequest(qr_type="room", room_id=room_map["204"].id, room_number="204", request_type="towels", details="2 extra bath towels requested via Room QR", status="open"),
        ])

    # 14. Seed QR Codes (Room, Table, Reception, Banquet)
    if not db.execute(select(QRCode)).scalars().first():
        db.add(QRCode(token="reception-main", qr_type="reception", label="Main Reception Desk", target_id=""))
        db.add(QRCode(token="banquet-darbar", qr_type="banquet", label="Darbar Banquet Hall Enquiries", target_id=hall.id))
        for rnum in ("101", "204", "304", "305"):
            rm = room_map[rnum]
            db.add(QRCode(token=f"room-{rnum}", qr_type="room", label=f"Room {rnum}", target_id=rm.id))
        for t in tables[:4]:
            db.add(QRCode(token=f"table-{t.table_number.lower()}", qr_type="restaurant_table", label=f"Table {t.table_number}", target_id=t.id))

    db.commit()
    return {"seeded": True, "new_records_created": created}


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        print(seed_database(db))
    finally:
        db.close()
