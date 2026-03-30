from app.config.database import SessionLocal
from app.models.customer import Customer
from datetime import datetime


def get_or_create_customer(phone_number: str, name: str = None):
    """
    Lookup customer by phone_number.
    If exists → return it (and update name if provided).
    If not → create a new customer.

    Returns: Customer object
    """
    db = SessionLocal()
    try:
        customer = db.query(Customer).filter(
            Customer.phone_number == phone_number
        ).first()

        if customer:
            # Update name if a new one is provided and current is empty or different
            if name and name != customer.name:
                customer.name = name
                customer.updated_at = datetime.utcnow()
                db.commit()
                db.refresh(customer)
                print(f"👤 Customer updated: {phone_number} → {name}")
            return customer

        # Create new customer
        customer = Customer(
            phone_number=phone_number,
            name=name
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
        print(f"🆕 New customer created: {phone_number} ({name or 'unnamed'})")
        return customer

    except Exception as e:
        db.rollback()
        print(f"❌ Customer DB error: {e}")
        raise
    finally:
        db.close()


def get_customer_by_phone(phone_number: str):
    """
    Lookup a customer by phone number.
    Returns Customer or None.
    """
    db = SessionLocal()
    try:
        return db.query(Customer).filter(
            Customer.phone_number == phone_number
        ).first()
    finally:
        db.close()


def update_customer_name(phone_number: str, name: str):
    """
    Update a customer's name.
    Returns updated Customer or None.
    """
    db = SessionLocal()
    try:
        customer = db.query(Customer).filter(
            Customer.phone_number == phone_number
        ).first()

        if customer:
            customer.name = name
            customer.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(customer)
            return customer
        return None
    finally:
        db.close()
