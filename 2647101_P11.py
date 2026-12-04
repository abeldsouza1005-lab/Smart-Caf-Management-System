
import streamlit as st
import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
from datetime import date

# ---------------- DATABASE CONNECTION ----------------

DB_NAME = "cafe.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_database():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS Menu (
            item_id INTEGER PRIMARY KEY,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL CHECK(price >= 0),
            stock INTEGER NOT NULL CHECK(stock >= 0)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS Orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            order_date TEXT NOT NULL,
            total_amount REAL NOT NULL,
            discount REAL NOT NULL,
            final_amount REAL NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('Completed','Cancelled'))
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS OrderDetails (
            detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER,
            item_id INTEGER,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            subtotal REAL NOT NULL,
            FOREIGN KEY(order_id) REFERENCES Orders(order_id),
            FOREIGN KEY(item_id) REFERENCES Menu(item_id)
        )
    """)

    # Insert initial menu only if the table is empty
    cur.execute("SELECT COUNT(*) FROM Menu")
    if cur.fetchone()[0] == 0:
        menu = [
            (101, "Cappuccino", "Beverages", 120, 30),
            (102, "Cold Coffee", "Beverages", 150, 25),
            (103, "Veg Sandwich", "Snacks", 100, 20),
            (104, "French Fries", "Snacks", 90, 35),
            (105, "Chicken Burger", "Main Course", 180, 15),
            (106, "White Sauce Pasta", "Main Course", 220, 20),
            (107, "Chocolate Brownie", "Desserts", 130, 12),
            (108, "Ice Cream", "Desserts", 80, 25)
        ]

        cur.executemany("""
            INSERT INTO Menu VALUES (?, ?, ?, ?, ?)
        """, menu)

    conn.commit()
    conn.close()


# ---------------- HELPER FUNCTIONS ----------------

def read_query(query, params=()):
    conn = get_connection()
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


def get_discount(total):
    if total >= 1500:
        return 0.15
    elif total >= 1000:
        return 0.10
    elif total >= 500:
        return 0.05
    return 0


def stock_status(stock):
    if stock == 0:
        return "Out of Stock"
    elif stock <= 5:
        return "Critical Stock"
    elif stock <= 10:
        return "Low Stock"
    return "Sufficient Stock"


def cancel_order(order_id):
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute("BEGIN")

        cur.execute("""
            SELECT status FROM Orders WHERE order_id = ?
        """, (order_id,))

        order = cur.fetchone()

        if order is None or order[0] != "Completed":
            raise ValueError("Order does not exist or is already cancelled.")

        cur.execute("""
            SELECT item_id, quantity
            FROM OrderDetails
            WHERE order_id = ?
        """, (order_id,))

        items = cur.fetchall()

        for item_id, quantity in items:
            cur.execute("""
                UPDATE Menu SET stock = stock + ?
                WHERE item_id = ?
            """, (quantity, item_id))

        cur.execute("""
            UPDATE Orders
            SET status = 'Cancelled'
            WHERE order_id = ? AND status = 'Completed'
        """, (order_id,))

        if cur.rowcount != 1:
            raise ValueError("Cancellation unsuccessful.")

        conn.commit()
        return True, "Order cancelled and stock restored."

    except Exception as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


# ---------------- PAGE CONFIGURATION ----------------

st.set_page_config(
    page_title="Smart Cafe Management",
    page_icon="☕",
    layout="wide"
)

create_database()

if "cart" not in st.session_state:
    st.session_state.cart = {}

st.title("☕ Smart Café Management System")
st.caption("Café Order, Menu, Inventory and Sales Management")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Manage Menu",
        "Place Order",
        "Order History",
        "Inventory Management",
        "Sales Reports"
    ]
)

# ---------------- DASHBOARD ----------------

if page == "Dashboard":

    st.header("Café Dashboard")

    menu = read_query("SELECT * FROM Menu")
    orders = read_query("SELECT * FROM Orders")

    completed = orders[orders["status"] == "Completed"]

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Menu Items", len(menu))
    col2.metric("Total Orders", len(orders))
    col3.metric("Completed Orders", len(completed))
    col4.metric(
        "Net Revenue",
        f"₹{completed['final_amount'].sum():,.2f}"
    )

    st.subheader("Current Menu")
    st.dataframe(menu, use_container_width=True)

    st.subheader("Recent Orders")
    st.dataframe(orders.tail(5), use_container_width=True)


# ---------------- MANAGE MENU ----------------

elif page == "Manage Menu":

    st.header("Manage Menu Items")

    menu = read_query("SELECT * FROM Menu")
    st.dataframe(menu, use_container_width=True)

    st.subheader("Add New Menu Item")

    with st.form("add_menu"):
        item_id = st.number_input("Item ID", min_value=1, step=1)
        name = st.text_input("Item Name")
        category = st.selectbox(
            "Category",
            ["Beverages", "Snacks", "Main Course", "Desserts"]
        )
        price = st.number_input("Price (₹)", min_value=0.0)
        stock = st.number_input("Stock", min_value=0, step=1)

        add = st.form_submit_button("Add Item")

        if add:
            if not name.strip():
                st.error("Item name cannot be empty.")
            else:
                conn = get_connection()
                try:
                    conn.execute("""
                        INSERT INTO Menu VALUES (?, ?, ?, ?, ?)
                    """, (item_id, name.strip(), category, price, stock))
                    conn.commit()
                    st.success("Menu item added successfully!")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("Duplicate Item ID or invalid data.")
                finally:
                    conn.close()

    st.divider()

    st.subheader("Update Menu Item")

    if not menu.empty:
        selected = st.selectbox(
            "Select Item",
            menu["item_id"].tolist(),
            format_func=lambda x: f"{x} - {menu.loc[menu['item_id'] == x, 'item_name'].iloc[0]}"
        )

        item = menu[menu["item_id"] == selected].iloc[0]

        with st.form("update_menu"):
            new_price = st.number_input(
                "New Price",
                min_value=0.0,
                value=float(item["price"])
            )
            new_stock = st.number_input(
                "New Stock",
                min_value=0,
                value=int(item["stock"])
            )

            update = st.form_submit_button("Update Item")

            if update:
                conn = get_connection()
                conn.execute("""
                    UPDATE Menu SET price=?, stock=? WHERE item_id=?
                """, (new_price, new_stock, selected))
                conn.commit()
                conn.close()
                st.success("Item updated!")
                st.rerun()

        st.subheader("Delete Menu Item")

        if st.button("Delete Selected Item"):
            conn = get_connection()
            cur = conn.cursor()

            cur.execute("""
                SELECT COUNT(*) FROM OrderDetails WHERE item_id=?
            """, (selected,))

            if cur.fetchone()[0] > 0:
                st.error("Cannot delete an item with order history.")
            else:
                cur.execute("DELETE FROM Menu WHERE item_id=?", (selected,))
                conn.commit()
                st.success("Item deleted!")
                st.rerun()

            conn.close()


# ---------------- PLACE ORDER ----------------

elif page == "Place Order":

    st.header("Place Customer Order")

    customer = st.text_input("Customer Name")

    menu = read_query("SELECT * FROM Menu WHERE stock > 0")

    if menu.empty:
        st.warning("No menu items are currently available.")
    else:
        st.subheader("Select Food Items")

        selected_item = st.selectbox(
            "Choose Item",
            menu["item_id"].tolist(),
            format_func=lambda x: (
                f"{menu.loc[menu['item_id']==x, 'item_name'].iloc[0]} "
                f"- ₹{menu.loc[menu['item_id']==x, 'price'].iloc[0]}"
            )
        )

        available = int(
            menu.loc[menu["item_id"] == selected_item, "stock"].iloc[0]
        )

        quantity = st.number_input(
            "Quantity",
            min_value=1,
            max_value=available,
            step=1
        )

        if st.button("Add to Cart"):
            old_quantity = st.session_state.cart.get(selected_item, 0)

            if old_quantity + quantity > available:
                st.error("Requested quantity exceeds available stock.")
            else:
                st.session_state.cart[selected_item] = old_quantity + quantity
                st.success("Item added to cart!")

    st.divider()
    st.subheader("Shopping Cart")

    cart_total = 0
    cart_rows = []

    for item_id, qty in st.session_state.cart.items():

        item = read_query(
            "SELECT * FROM Menu WHERE item_id=?",
            (item_id,)
        )

        if not item.empty:
            name = item.iloc[0]["item_name"]
            price = float(item.iloc[0]["price"])
            subtotal = price * qty
            cart_total += subtotal

            cart_rows.append({
                "Item": name,
                "Quantity": qty,
                "Unit Price": price,
                "Subtotal": subtotal
            })

    if cart_rows:

        st.dataframe(pd.DataFrame(cart_rows), use_container_width=True)

        discount_rate = get_discount(cart_total)
        discount_amount = cart_total * discount_rate
        final_amount = cart_total - discount_amount

        st.write(f"**Total Amount: ₹{cart_total:.2f}**")
        st.write(f"**Discount: {discount_rate*100:.0f}%**")
        st.write(f"**Discount Amount: ₹{discount_amount:.2f}**")
        st.subheader(f"Final Payable: ₹{final_amount:.2f}")

        if st.button("Confirm Order"):

            if not customer.strip():
                st.error("Enter customer name.")
            else:
                conn = get_connection()
                cur = conn.cursor()

                try:
                    cur.execute("BEGIN")

                    # Recheck stock and prices inside transaction
                    purchase_items = []
                    total = 0

                    for item_id, qty in st.session_state.cart.items():

                        cur.execute("""
                            SELECT item_name, price, stock
                            FROM Menu WHERE item_id=?
                        """, (item_id,))

                        item = cur.fetchone()

                        if item is None or item[2] < qty:
                            raise ValueError(
                                f"Insufficient stock for {item[0] if item else item_id}."
                            )

                        name, price, stock = item
                        subtotal = price * qty
                        total += subtotal

                        purchase_items.append(
                            (item_id, qty, price, subtotal)
                        )

                    discount_rate = get_discount(total)
                    discount = total * discount_rate
                    final = total - discount

                    cur.execute("""
                        INSERT INTO Orders
                        (customer_name, order_date, total_amount,
                         discount, final_amount, status)
                        VALUES (?, ?, ?, ?, ?, 'Completed')
                    """, (
                        customer.strip(),
                        str(date.today()),
                        total,
                        discount,
                        final
                    ))

                    order_id = cur.lastrowid

                    for item_id, qty, price, subtotal in purchase_items:

                        cur.execute("""
                            INSERT INTO OrderDetails
                            (order_id, item_id, quantity, unit_price, subtotal)
                            VALUES (?, ?, ?, ?, ?)
                        """, (order_id, item_id, qty, price, subtotal))

                        cur.execute("""
                            UPDATE Menu SET stock=stock-?
                            WHERE item_id=? AND stock>=?
                        """, (qty, item_id, qty))

                        if cur.rowcount != 1:
                            raise ValueError("Stock update failed.")

                    conn.commit()
                    st.session_state.cart = {}
                    st.success(
                        f"Order #{order_id} placed successfully! "
                        f"Final bill: ₹{final:.2f}"
                    )
                    st.rerun()

                except Exception as e:
                    conn.rollback()
                    st.error(f"Order failed: {e}")

                finally:
                    conn.close()

        if st.button("Clear Cart"):
            st.session_state.cart = {}
            st.rerun()

    else:
        st.info("Your shopping cart is empty.")


# ---------------- ORDER HISTORY ----------------

elif page == "Order History":

    st.header("Order History")

    customer_filter = st.text_input("Search Customer Name")

    status_filter = st.selectbox(
        "Filter by Status",
        ["All", "Completed", "Cancelled"]
    )

    date_filter = st.date_input(
        "Filter by Order Date",
        value=None
    )

    query = "SELECT * FROM Orders WHERE customer_name LIKE ?"
    params = [f"%{customer_filter}%"]

    if status_filter != "All":
        query += " AND status=?"
        params.append(status_filter)

    if date_filter:
        query += " AND order_date=?"
        params.append(str(date_filter))

    orders = read_query(query, tuple(params))

    st.dataframe(orders, use_container_width=True)

    if not orders.empty:

        order_id = st.selectbox(
            "Select Order ID",
            orders["order_id"].tolist()
        )

        if st.button("View Order Details"):
            details = read_query("""
                SELECT M.item_name, D.quantity,
                       D.unit_price, D.subtotal
                FROM OrderDetails D
                JOIN Menu M ON D.item_id=M.item_id
                WHERE D.order_id=?
            """, (order_id,))

            st.dataframe(details, use_container_width=True)

        selected_order = orders[
            orders["order_id"] == order_id
        ].iloc[0]

        if selected_order["status"] == "Completed":

            if st.button("Cancel Order"):
                success, message = cancel_order(order_id)

                if success:
                    st.success(message)
                    st.rerun()
                else:
                    st.error(message)


# ---------------- INVENTORY MANAGEMENT ----------------

elif page == "Inventory Management":

    st.header("Inventory Management")

    inventory = read_query("SELECT * FROM Menu")

    inventory["Stock Status"] = inventory["stock"].apply(stock_status)

    category_filter = st.selectbox(
        "Filter Category",
        ["All"] + sorted(inventory["category"].unique().tolist())
    )

    status_filter = st.selectbox(
        "Filter Stock Status",
        [
            "All",
            "Out of Stock",
            "Critical Stock",
            "Low Stock",
            "Sufficient Stock"
        ]
    )

    filtered = inventory.copy()

    if category_filter != "All":
        filtered = filtered[
            filtered["category"] == category_filter
        ]

    if status_filter != "All":
        filtered = filtered[
            filtered["Stock Status"] == status_filter
        ]

    st.dataframe(filtered, use_container_width=True)

    st.subheader("Stock Classification")

    for _, row in filtered.iterrows():

        status = row["Stock Status"]

        if status == "Out of Stock":
            st.error(f"{row['item_name']} - {status}")
        elif status == "Critical Stock":
            st.warning(f"{row['item_name']} - {status}")
        elif status == "Low Stock":
            st.info(f"{row['item_name']} - {status}")
        else:
            st.success(f"{row['item_name']} - {status}")

    st.divider()
    st.subheader("Restock Items")

    if not inventory.empty:

        item_id = st.selectbox(
            "Select Item to Restock",
            inventory["item_id"].tolist(),
            format_func=lambda x: (
                inventory.loc[
                    inventory["item_id"] == x, "item_name"
                ].iloc[0]
            )
        )

        restock_quantity = st.number_input(
            "Additional Quantity",
            min_value=1,
            step=1
        )

        if st.button("Restock"):
            conn = get_connection()
            conn.execute("""
                UPDATE Menu SET stock=stock+? WHERE item_id=?
            """, (restock_quantity, item_id))
            conn.commit()
            conn.close()
            st.success("Stock updated successfully!")
            st.rerun()


# ---------------- SALES REPORTS ----------------

elif page == "Sales Reports":

    st.header("Sales Analytics Dashboard")

    start_date = st.date_input(
        "Start Date",
        value=date.today().replace(day=1),
        key="start_date"
    )

    end_date = st.date_input(
        "End Date",
        value=date.today(),
        key="end_date"
    )

    if start_date > end_date:
        st.error("Start date cannot be after end date.")

    else:

        orders = read_query("""
            SELECT * FROM Orders
            WHERE order_date BETWEEN ? AND ?
        """, (str(start_date), str(end_date)))

        completed = orders[
            orders["status"] == "Completed"
        ]

        revenue = completed["final_amount"].sum()
        count = len(completed)

        avg_order = revenue / count if count > 0 else 0

        inventory = read_query("SELECT * FROM Menu")

        low_stock = len(
            inventory[
                (inventory["stock"] >= 1) &
                (inventory["stock"] <= 10)
            ]
        )

        # Four KPI metrics
        c1, c2, c3, c4 = st.columns(4)

        c1.metric("Net Revenue", f"₹{revenue:,.2f}")
        c2.metric("Completed Orders", count)
        c3.metric("Average Order Value", f"₹{avg_order:,.2f}")
        c4.metric("Low/Critical Stock", low_stock)

        # Gross sales by category
        category_sales = read_query("""
            SELECT M.category,
                   SUM(D.subtotal) AS gross_sales
            FROM OrderDetails D
            JOIN Orders O ON D.order_id=O.order_id
            JOIN Menu M ON D.item_id=M.item_id
            WHERE O.status='Completed'
            AND O.order_date BETWEEN ? AND ?
            GROUP BY M.category
        """, (str(start_date), str(end_date)))

        st.subheader("Gross Sales by Category")

        if not category_sales.empty:
            fig, ax = plt.subplots()
            ax.bar(
                category_sales["category"],
                category_sales["gross_sales"]
            )
            ax.set_ylabel("Gross Sales (₹)")
            ax.set_xlabel("Category")
            ax.set_title("Category-wise Gross Sales")
            plt.xticks(rotation=20)
            st.pyplot(fig)
            plt.close(fig)
        else:
            st.info("No sales data available.")

        # Daily net sales
        daily_sales = read_query("""
            SELECT order_date, SUM(final_amount) AS net_sales
            FROM Orders
            WHERE status='Completed'
            AND order_date BETWEEN ? AND ?
            GROUP BY order_date
            ORDER BY order_date
        """, (str(start_date), str(end_date)))

        st.subheader("Daily Net Sales")

        if not daily_sales.empty:
            fig, ax = plt.subplots()
            ax.plot(
                daily_sales["order_date"],
                daily_sales["net_sales"],
                marker="o"
            )
            ax.set_ylabel("Net Sales (₹)")
            ax.set_xlabel("Date")
            ax.set_title("Daily Net Sales")
            plt.xticks(rotation=30)
            st.pyplot(fig)
            plt.close(fig)
        else:
            st.info("No daily sales data available.")

        # Order distribution
        st.subheader("Completed vs Cancelled Orders")

        distribution = orders["status"].value_counts()

        if not distribution.empty:
            fig, ax = plt.subplots()
            ax.pie(
                distribution.values,
                labels=distribution.index,
                autopct="%1.1f%%",
                startangle=90
            )
            ax.set_title("Order Distribution")
            st.pyplot(fig)
            plt.close(fig)
        else:
            st.info("No orders available.")

        # Best-selling food items
        st.subheader("Top 5 Best-Selling Items")

        best_sellers = read_query("""
            SELECT M.item_name,
                   SUM(D.quantity) AS total_quantity
            FROM OrderDetails D
            JOIN Orders O ON D.order_id=O.order_id
            JOIN Menu M ON D.item_id=M.item_id
            WHERE O.status='Completed'
            AND O.order_date BETWEEN ? AND ?
            GROUP BY M.item_id, M.item_name
            ORDER BY total_quantity DESC
            LIMIT 5
        """, (str(start_date), str(end_date)))

        st.dataframe(best_sellers, use_container_width=True)

        # CSV report
        st.subheader("Download Sales Report")

        report = read_query("""
            SELECT O.order_id, O.customer_name, O.order_date,
                   O.total_amount, O.discount,
                   O.final_amount, O.status
            FROM Orders O
            WHERE O.order_date BETWEEN ? AND ?
            ORDER BY O.order_date
        """, (str(start_date), str(end_date)))

        csv = report.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Sales Report (CSV)",
            data=csv,
            file_name="cafe_sales_report.csv",
            mime="text/csv"
        )

# ---------------- END ----------------

st.sidebar.success("Smart Café System Running")
st.sidebar.caption("Python DB-API | SQLite | Streamlit")
