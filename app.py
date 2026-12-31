
import os
import secrets
import time
from decimal import Decimal, InvalidOperation

import requests

from flask import (
    Flask, request, jsonify, session,
    send_from_directory, render_template, redirect, url_for
)
import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY", "change-this-secret-key"
)

FRONTEND_URL = os.environ.get(
    "FRONTEND_URL", "http://localhost:5000"
)

# Agmarknet mandi data API
MANDI_API_URL = "https://api.dharun.dev/v1/mandi"


# MYSQL CONNECTION
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password=os.getenv("DB_PASSWORD"),
        database="farmer_market"
    )


# CREATE MARKET PRICES TABLE
def create_market_prices_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS market_prices (
            price_id INT AUTO_INCREMENT PRIMARY KEY,
            crop_name VARCHAR(100) NOT NULL,
            market_name VARCHAR(150) NOT NULL,
            price_per_kg DECIMAL(10,2) NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY unique_crop_market (crop_name, market_name)
        )
    """)


# HOME PAGE
@app.route("/")
def home():
    return send_from_directory(".", "index.html")


# REGISTRATION
@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or request.form

    name = data.get("name")
    email = data.get("email")
    mobile = data.get("mobile")
    role = data.get("role")
    password = data.get("password")

    if not all([name, email, mobile, role, password]):
        return jsonify({"message": "Please fill all fields"}), 400

    role = role.strip().lower()
    email = email.strip().lower()

    if role not in ["farmer", "buyer"]:
        return jsonify({"message": "Invalid role"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)

        cursor.execute(
            "SELECT user_id FROM users WHERE email=%s",
            (email,)
        )

        if cursor.fetchone():
            return jsonify({"message": "Email already registered"}), 409

        hashed_password = generate_password_hash(password)

        cursor.execute(
            """INSERT INTO users
            (name, email, mobile, `PASSWORD`, role)
            VALUES (%s, %s, %s, %s, %s)""",
            (name, email, mobile, hashed_password, role)
        )

        conn.commit()

        session.clear()
        session["user_id"] = cursor.lastrowid
        session["role"] = role
        session["name"] = name

        dashboard = (
            url_for("farmer_dashboard_page")
            if role == "farmer"
            else url_for("buyer_dashboard_page")
        )

        return jsonify({
            "message": "Registration successful",
            "name": name,
            "role": role,
            "redirect": dashboard
        }), 201

    except Error as e:
        app.logger.exception("Registration error")
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    data = request.get_json(silent=True)
    if data is None:
        data = request.form

    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return jsonify({
            "message": "Enter email and password"
        }), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            """SELECT user_id, name, email,
            `PASSWORD` AS password, role
            FROM users WHERE email=%s""",
            (email.strip().lower(),)
        )

        user = cursor.fetchone()

        if not user:
            return jsonify({
                "message": "Email is not registered"
            }), 404

        if not check_password_hash(user["password"], password):
            return jsonify({
                "message": "Incorrect password. Please try again."
            }), 401

        session.clear()
        session["user_id"] = user["user_id"]
        session["role"] = user["role"]
        session["name"] = user["name"]

        if user["role"].lower() == "farmer":
            dashboard = url_for("farmer_dashboard_page")
        elif user["role"].lower() == "buyer":
            dashboard = url_for("buyer_dashboard_page")
        else:
            return jsonify({"message": "Invalid user role"}), 400

        if request.is_json:
            return jsonify({
                "message": "Login successful",
                "name": user["name"],
                "role": user["role"],
                "redirect": dashboard
            })

        return redirect(dashboard)

    except Error as e:
        app.logger.exception("Login error")
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# PROFILE: GET AND UPDATE
@app.route("/api/profile", methods=["GET", "PUT"])
def user_profile():
    if "user_id" not in session:
        return jsonify({"message": "Please login first"}), 401

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        if request.method == "GET":
            cursor.execute(
                """SELECT user_id, name, email, mobile, role
                FROM users WHERE user_id=%s""",
                (session["user_id"],)
            )

            user = cursor.fetchone()

            if not user:
                return jsonify({"message": "User not found"}), 404

            return jsonify(user)

        data = request.get_json(silent=True) or {}

        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        mobile = (data.get("mobile") or "").strip()

        if not name or not email:
            return jsonify({
                "message": "Name and email are required"
            }), 400

        if len(name) > 100 or len(email) > 100 or len(mobile) > 15:
            return jsonify({
                "message": "One or more fields exceed the allowed length"
            }), 400

        cursor.execute(
            """SELECT user_id FROM users
            WHERE email=%s AND user_id != %s""",
            (email, session["user_id"])
        )

        if cursor.fetchone():
            return jsonify({
                "message": "This email is already registered"
            }), 409

        cursor.execute(
            """UPDATE users
            SET name=%s, email=%s, mobile=%s
            WHERE user_id=%s""",
            (name, email, mobile or None, session["user_id"])
        )

        conn.commit()
        session["name"] = name

        return jsonify({
            "message": "Profile updated successfully",
            "name": name,
            "email": email,
            "mobile": mobile,
            "role": session["role"]
        })

    except Error as e:
        app.logger.exception("Profile error")
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# CHECK CURRENT LOGIN SESSION
@app.route("/api/me", methods=["GET"])
def current_user():
    if "user_id" not in session:
        return jsonify({
            "logged_in": False,
            "message": "Please login"
        }), 401

    return jsonify({
        "logged_in": True,
        "user_id": session["user_id"],
        "name": session.get("name"),
        "role": session.get("role")
    })


# LOGOUT
@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out successfully"})


# FORGOT PASSWORD PAGE
@app.route("/forgot-password", methods=["GET"])
def forgot_password():
    return render_template("forgot_password.html")


# SEND DEMO OTP
@app.route("/api/forgot-password/send-otp", methods=["POST"])
def send_demo_otp():
    data = request.get_json(silent=True) or {}
    mobile = (data.get("mobile") or "").strip()

    if len(mobile) != 10 or not mobile.isdigit():
        return jsonify({
            "message": "Enter a valid 10-digit mobile number"
        }), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            "SELECT user_id FROM users WHERE mobile=%s",
            (mobile,)
        )

        users = cursor.fetchall()

        if not users:
            return jsonify({
                "message": "Mobile number is not registered"
            }), 404

        otp = str(secrets.randbelow(900000) + 100000)

        session["reset_mobile"] = mobile
        session["reset_otp"] = otp
        session["reset_otp_expiry"] = time.time() + 300
        session["reset_verified"] = False

        return jsonify({
            "message": "Demo OTP generated successfully",
            "demo_otp": otp
        })

    except Error:
        app.logger.exception("Demo OTP database error")
        return jsonify({
            "message": "Database error while generating OTP"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# VERIFY DEMO OTP
@app.route("/api/forgot-password/verify-otp", methods=["POST"])
def verify_demo_otp():
    data = request.get_json(silent=True) or {}
    entered_otp = (data.get("otp") or "").strip()

    if not session.get("reset_mobile") or not session.get("reset_otp"):
        return jsonify({
            "message": "Please request an OTP first"
        }), 400

    if time.time() > session.get("reset_otp_expiry", 0):
        session.pop("reset_otp", None)
        session.pop("reset_mobile", None)
        return jsonify({
            "message": "OTP expired. Please request a new OTP"
        }), 400

    if entered_otp != session.get("reset_otp"):
        return jsonify({"message": "Incorrect OTP"}), 400

    session.pop("reset_otp", None)
    session["reset_verified"] = True
    session["reset_verified_expiry"] = time.time() + 300

    return jsonify({"message": "OTP verified successfully"})


# RESET PASSWORD
@app.route("/api/forgot-password/reset", methods=["POST"])
def reset_password():
    if not session.get("reset_verified"):
        return jsonify({
            "message": "Please verify OTP first"
        }), 401

    if time.time() > session.get("reset_verified_expiry", 0):
        session.pop("reset_verified", None)
        session.pop("reset_mobile", None)
        return jsonify({
            "message": "Verification expired. Please start again"
        }), 400

    data = request.get_json(silent=True) or {}

    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if len(password) < 8:
        return jsonify({
            "message": "Password must contain at least 8 characters"
        }), 400

    if password != confirm_password:
        return jsonify({
            "message": "Passwords do not match"
        }), 400

    mobile = session.get("reset_mobile")

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)

        hashed_password = generate_password_hash(password)

        cursor.execute(
            """UPDATE users SET `PASSWORD`=%s
            WHERE mobile=%s""",
            (hashed_password, mobile)
        )

        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({"message": "User not found"}), 404

        session.pop("reset_mobile", None)
        session.pop("reset_verified", None)
        session.pop("reset_verified_expiry", None)
        session.pop("reset_otp", None)
        session.pop("reset_otp_expiry", None)

        return jsonify({
            "message": "Password reset successfully. Please login."
        })

    except Error as e:
        app.logger.exception("Password reset error")
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# FARMER DASHBOARD PAGE
@app.route("/farmer-dashboard")
def farmer_dashboard_page():
    if session.get("role") != "farmer":
        return "Please login as a farmer first", 401

    return render_template("farmer_dashboard.html")


# BUYER DASHBOARD PAGE
@app.route("/buyer-dashboard")
def buyer_dashboard_page():
    if session.get("role") != "buyer":
        return "Please login as a buyer first", 401

    return render_template("buyer_dashboard.html")


# GET FARMERS
@app.route("/api/farmers", methods=["GET"])
def get_farmers():
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            """SELECT user_id, name, email, mobile
            FROM users WHERE role='farmer'"""
        )

        return jsonify(cursor.fetchall())

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# FARMER DASHBOARD DATA
@app.route("/api/farmer/dashboard", methods=["GET"])
def farmer_dashboard():
    if session.get("role") != "farmer":
        return jsonify({"message": "Farmer login required"}), 401

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            """SELECT COUNT(*) AS total_products
            FROM products WHERE farmer_id=%s""",
            (session["user_id"],)
        )
        products = cursor.fetchone()["total_products"]

        cursor.execute(
            """SELECT COUNT(*) AS total_orders
            FROM orders
            JOIN products ON orders.product_id=products.product_id
            WHERE products.farmer_id=%s""",
            (session["user_id"],)
        )
        orders = cursor.fetchone()["total_orders"]

        return jsonify({
            "total_products": products,
            "total_orders": orders
        })

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# VIEW PRODUCTS
@app.route("/api/products", methods=["GET"])
def get_products():
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            """SELECT products.*, users.name AS farmer_name
            FROM products
            JOIN users ON products.farmer_id=users.user_id"""
        )

        return jsonify(cursor.fetchall())

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# ADD PRODUCT
@app.route("/api/products", methods=["POST"])
def add_product():
    if session.get("role") != "farmer":
        return jsonify({"message": "Farmer login required"}), 401

    data = request.get_json(silent=True) or {}

    product_name = data.get("product_name")
    quantity = data.get("quantity")
    price = data.get("price")
    description = data.get("description", "")

    if not product_name or quantity is None or price is None:
        return jsonify({"message": "Fill all product details"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """INSERT INTO products
            (farmer_id, product_name, quantity, price, description)
            VALUES (%s, %s, %s, %s, %s)""",
            (
                session["user_id"],
                product_name,
                quantity,
                price,
                description
            )
        )

        conn.commit()

        return jsonify({"message": "Product added successfully"})

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# FARMER'S PRODUCTS
@app.route("/api/my-products", methods=["GET"])
def my_products():
    if session.get("role") != "farmer":
        return jsonify({"message": "Farmer login required"}), 401

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            "SELECT * FROM products WHERE farmer_id=%s",
            (session["user_id"],)
        )

        return jsonify(cursor.fetchall())

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# EDIT PRODUCT
@app.route("/api/products/<int:product_id>", methods=["PUT"])
def edit_product(product_id):
    if session.get("role") != "farmer":
        return jsonify({"message": "Farmer login required"}), 401

    data = request.get_json(silent=True) or {}

    product_name = (data.get("product_name") or "").strip()
    quantity = data.get("quantity")
    price = data.get("price")
    description = data.get("description", "")

    if not product_name or quantity is None or price is None:
        return jsonify({"message": "Fill all product details"}), 400

    try:
        quantity = int(quantity)
        price = float(price)

        if quantity <= 0 or price < 0:
            return jsonify({
                "message": "Enter valid quantity and price"
            }), 400

    except (ValueError, TypeError):
        return jsonify({
            "message": "Quantity and price must be valid numbers"
        }), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """UPDATE products
            SET product_name=%s, quantity=%s, price=%s, description=%s
            WHERE product_id=%s AND farmer_id=%s""",
            (
                product_name,
                quantity,
                price,
                description,
                product_id,
                session["user_id"]
            )
        )

        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({"message": "Product not found"}), 404

        return jsonify({"message": "Product updated successfully"})

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# DELETE PRODUCT
@app.route("/api/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    if session.get("role") != "farmer":
        return jsonify({"message": "Farmer login required"}), 401

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """DELETE FROM products
            WHERE product_id=%s AND farmer_id=%s""",
            (product_id, session["user_id"])
        )

        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({"message": "Product not found"}), 404

        return jsonify({"message": "Product deleted successfully"})

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# PLACE ORDER WITH AUTOMATIC STOCK REDUCTION
@app.route("/api/orders", methods=["POST"])
def place_order():
    if session.get("role") != "buyer":
        return jsonify({"message": "Buyer login required"}), 401

    data = request.get_json(silent=True) or {}

    product_id = data.get("product_id")
    requested_quantity = data.get("quantity")

    if product_id is None or requested_quantity is None:
        return jsonify({
            "message": "Enter product and quantity"
        }), 400

    try:
        product_id = int(product_id)
        requested_quantity = Decimal(str(requested_quantity))

        if product_id <= 0:
            raise ValueError()

        if not requested_quantity.is_finite() or requested_quantity <= 0:
            raise ValueError()

    except (ValueError, TypeError, InvalidOperation):
        return jsonify({
            "message": "Enter a valid product and positive quantity"
        }), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            """SELECT product_id, product_name, quantity
            FROM products
            WHERE product_id=%s
            FOR UPDATE""",
            (product_id,)
        )

        product = cursor.fetchone()

        if not product:
            conn.rollback()
            return jsonify({"message": "Product not found"}), 404

        available_quantity = Decimal(str(product["quantity"] or 0))

        if requested_quantity > available_quantity:
            conn.rollback()
            return jsonify({
                "message": "Insufficient stock. Only "
                + str(available_quantity) + " KG is available."
            }), 400

        cursor.execute(
            """UPDATE products
            SET quantity=quantity-%s
            WHERE product_id=%s AND quantity >= %s""",
            (requested_quantity, product_id, requested_quantity)
        )

        if cursor.rowcount != 1:
            conn.rollback()
            return jsonify({
                "message": "Stock changed. Please refresh and try again."
            }), 409

        cursor.execute(
            """INSERT INTO orders
            (buyer_id, product_id, quantity, status)
            VALUES (%s, %s, %s, %s)""",
            (
                session["user_id"],
                product_id,
                requested_quantity,
                "Pending"
            )
        )

        order_id = cursor.lastrowid
        conn.commit()

        remaining_stock = available_quantity - requested_quantity

        return jsonify({
            "message": "Order placed successfully. Stock updated.",
            "order_id": order_id,
            "product_name": product["product_name"],
            "ordered_quantity": str(requested_quantity),
            "remaining_stock": str(remaining_stock)
        }), 201

    except Error:
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Order placement database error")

        return jsonify({
            "message": "Unable to place order. Please try again."
        }), 500

    except Exception:
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Unexpected order placement error")

        return jsonify({
            "message": "An unexpected error occurred while placing the order."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# VIEW ORDERS
@app.route("/api/orders", methods=["GET"])
def get_orders():
    if "user_id" not in session:
        return jsonify({"message": "Please login"}), 401

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        if session["role"] == "buyer":
            cursor.execute(
                """SELECT orders.*, products.product_name
                FROM orders
                JOIN products ON orders.product_id=products.product_id
                WHERE orders.buyer_id=%s""",
                (session["user_id"],)
            )
        else:
            cursor.execute(
                """SELECT orders.*, products.product_name
                FROM orders
                JOIN products ON orders.product_id=products.product_id
                WHERE products.farmer_id=%s""",
                (session["user_id"],)
            )

        return jsonify(cursor.fetchall())

    except Error as e:
        return jsonify({"message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# UPDATE ORDER STATUS AND RESTORE STOCK WHEN REJECTED
@app.route("/api/orders/<int:order_id>/status", methods=["PUT"])
def update_order_status(order_id):
    if session.get("role") != "farmer":
        return jsonify({"message": "Farmer login required"}), 401

    data = request.get_json(silent=True) or {}
    new_status = data.get("status")

    allowed_statuses = [
        "Pending", "Accepted", "Rejected", "Completed"
    ]

    if new_status not in allowed_statuses:
        return jsonify({"message": "Invalid status"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        cursor.execute(
            """SELECT
                orders.order_id,
                orders.product_id,
                orders.quantity,
                orders.status,
                products.farmer_id
            FROM orders
            JOIN products
                ON orders.product_id=products.product_id
            WHERE orders.order_id=%s
            AND products.farmer_id=%s
            FOR UPDATE""",
            (order_id, session["user_id"])
        )

        order = cursor.fetchone()

        if not order:
            conn.rollback()
            return jsonify({"message": "Order not found"}), 404

        current_status = order["status"]

        if current_status == new_status:
            conn.rollback()
            return jsonify({
                "message": "Order already has this status",
                "status": current_status
            })

        if current_status in ["Rejected", "Completed"]:
            conn.rollback()
            return jsonify({
                "message": "This order is already final and cannot be changed."
            }), 400

        allowed_transitions = {
            "Pending": ["Accepted", "Rejected"],
            "Accepted": ["Completed", "Rejected"]
        }

        if new_status not in allowed_transitions.get(current_status, []):
            conn.rollback()
            return jsonify({
                "message": "This order status change is not allowed."
            }), 400

        stock_restored = False

        if new_status == "Rejected":
            order_quantity = Decimal(str(order["quantity"]))

            if not order_quantity.is_finite() or order_quantity <= 0:
                conn.rollback()
                return jsonify({
                    "message": "Invalid order quantity. Stock was not changed."
                }), 400

            cursor.execute(
                """UPDATE products
                SET quantity=quantity+%s
                WHERE product_id=%s AND farmer_id=%s""",
                (
                    order_quantity,
                    order["product_id"],
                    session["user_id"]
                )
            )

            if cursor.rowcount != 1:
                conn.rollback()
                return jsonify({
                    "message": "Could not restore product stock."
                }), 409

            stock_restored = True

        cursor.execute(
            """UPDATE orders
            SET status=%s
            WHERE order_id=%s AND status=%s""",
            (new_status, order_id, current_status)
        )

        if cursor.rowcount != 1:
            conn.rollback()
            return jsonify({
                "message": "Order status changed. Please refresh and try again."
            }), 409

        conn.commit()

        message = "Order status updated successfully."

        if stock_restored:
            message += " Rejected order quantity has been returned to stock."

        return jsonify({
            "message": message,
            "status": new_status,
            "stock_restored": stock_restored
        })

    except Error:
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Order status update database error")

        return jsonify({
            "message": "Unable to update order status. Please try again."
        }), 500

    except Exception:
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Unexpected order status error")

        return jsonify({
            "message": "An unexpected error occurred while updating the order."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# MANUAL MARKET PRICES: VIEW PRICES
@app.route("/api/market-prices", methods=["GET"])
def get_market_prices():
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True, buffered=True)

        create_market_prices_table(cursor)

        cursor.execute(
            "SELECT COUNT(*) AS total FROM market_prices"
        )
        result = cursor.fetchone()

        if result["total"] == 0:
            demo_prices = [
                ("Tomato", "Local Market", 30.00),
                ("Potato", "Local Market", 25.00),
                ("Onion", "Local Market", 35.00),
                ("Carrot", "Local Market", 40.00),
                ("Cabbage", "Local Market", 20.00),
                ("Brinjal", "Local Market", 32.00)
            ]

            cursor.executemany(
                """INSERT INTO market_prices
                (crop_name, market_name, price_per_kg)
                VALUES (%s, %s, %s)""",
                demo_prices
            )

        conn.commit()

        cursor.execute(
            """SELECT price_id, crop_name, market_name,
            price_per_kg, updated_at
            FROM market_prices
            ORDER BY crop_name"""
        )

        prices = cursor.fetchall()

        for item in prices:
            item["price_per_kg"] = float(item["price_per_kg"])

            if item["updated_at"]:
                item["updated_at"] = item["updated_at"].strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

        return jsonify(prices)

    except Error:
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Market prices error")

        return jsonify({
            "message": "Unable to load market prices"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# FARMER: ADD OR UPDATE MANUAL MARKET PRICE
@app.route("/api/market-prices", methods=["POST"])
def update_market_price():
    if session.get("role") != "farmer":
        return jsonify({
            "message": "Farmer login required"
        }), 401

    data = request.get_json(silent=True) or {}

    crop_name = (data.get("crop_name") or "").strip()
    market_name = (data.get("market_name") or "Local Market").strip()

    try:
        price = Decimal(str(data.get("price_per_kg")))

        if (
            not crop_name
            or not market_name
            or len(crop_name) > 100
            or len(market_name) > 150
            or not price.is_finite()
            or price <= 0
        ):
            raise ValueError()

    except (ValueError, TypeError, InvalidOperation):
        return jsonify({
            "message": "Enter a valid crop, market and positive price"
        }), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        create_market_prices_table(cursor)

        cursor.execute(
            """INSERT INTO market_prices
            (crop_name, market_name, price_per_kg)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
            price_per_kg = VALUES(price_per_kg)""",
            (crop_name, market_name, price)
        )

        conn.commit()

        return jsonify({
            "message": "Market price saved successfully"
        })

    except Error:
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Market price update error")

        return jsonify({
            "message": "Unable to save market price"
        }), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# AUTOMATIC AGMARKNET MANDI PRICES
@app.route("/api/live-market-prices", methods=["GET"])
def get_live_market_prices():
    # Read optional filters from the URL
    state = (request.args.get("state") or "Karnataka").strip()
    district = (request.args.get("district") or "").strip()
    market = (request.args.get("market") or "").strip()
    commodity = (request.args.get("commodity") or "").strip()

    try:
        limit = int(request.args.get("limit", 100))
        limit = max(1, min(limit, 1000))
    except (ValueError, TypeError):
        limit = 100

    # Build API query parameters
    params = {"limit": limit}

    # All India is selected by leaving state out of the API request
    if state.lower() not in ["all", "all india", "india"]:
        params["state"] = state

    if district:
        params["district"] = district

    if market:
        params["market"] = market

    if commodity:
        params["commodity"] = commodity

    try:
        response = requests.get(
            MANDI_API_URL,
            params=params,
            timeout=25
        )

        response.raise_for_status()
        api_result = response.json()

        if isinstance(api_result, list):
            records = api_result
            metadata = {}
        elif isinstance(api_result, dict):
            records = api_result.get("data", [])
            metadata = api_result.get("meta", {})
        else:
            records = []
            metadata = {}

        if not isinstance(records, list):
            records = []

        formatted_prices = []

        for item in records:
            if not isinstance(item, dict):
                continue

            # Support common field-name variations from the source
            arrival_date = (
                item.get("arrival_date")
                or item.get("date")
                or item.get("reported_date")
                or ""
            )

            crop_name = (
                item.get("commodity")
                or item.get("crop")
                or item.get("commodity_name")
                or ""
            )

            market_name = (
                item.get("market")
                or item.get("market_name")
                or ""
            )

            district_name = item.get("district") or ""
            state_name = item.get("state") or ""

            variety = item.get("variety") or ""
            grade = item.get("grade") or ""

            min_price_raw = (
                item.get("min_price")
                or item.get("minimum_price")
                or 0
            )

            max_price_raw = (
                item.get("max_price")
                or item.get("maximum_price")
                or 0
            )

            modal_price_raw = (
                item.get("modal_price")
                or item.get("modal")
                or 0
            )

            try:
                min_quintal = Decimal(str(min_price_raw))
                max_quintal = Decimal(str(max_price_raw))
                modal_quintal = Decimal(str(modal_price_raw))

                # Source prices are rupees per quintal.
                # One quintal equals 100 kilograms.
                min_per_kg = min_quintal / Decimal("100")
                max_per_kg = max_quintal / Decimal("100")
                modal_per_kg = modal_quintal / Decimal("100")

            except (InvalidOperation, ValueError, TypeError):
                continue

            formatted_prices.append({
                "date": str(arrival_date),
                "state": str(state_name),
                "district": str(district_name),
                "market": str(market_name),
                "crop": str(crop_name),
                "variety": str(variety),
                "grade": str(grade),
                "min_price_per_quintal": float(min_quintal),
                "max_price_per_quintal": float(max_quintal),
                "modal_price_per_quintal": float(modal_quintal),
                "min_price_per_kg": round(float(min_per_kg), 2),
                "max_price_per_kg": round(float(max_per_kg), 2),
                "modal_price_per_kg": round(float(modal_per_kg), 2)
            })

        source_info = metadata.get("source", {}) if isinstance(metadata, dict) else {}

        return jsonify({
            "success": True,
            "count": len(formatted_prices),
            "filters": {
                "state": state,
                "district": district,
                "market": market,
                "commodity": commodity,
                "limit": limit
            },
            "prices": formatted_prices,
            "source": source_info or {
                "name": "Agmarknet mandi prices via data.gov.in"
            },
            "note": (
                "Market prices are daily reported mandi prices. "
                "The source provides prices in rupees per quintal. "
                "The per-kg values are calculated by dividing by 100. "
                "Not every market reports every commodity every day."
            )
        })

    except requests.exceptions.Timeout:
        app.logger.warning("Mandi API request timed out")
        return jsonify({
            "success": False,
            "message": "The market-price service took too long to respond. Please try again."
        }), 504

    except requests.exceptions.RequestException:
        app.logger.exception("Mandi API request failed")
        return jsonify({
            "success": False,
            "message": "Unable to connect to the mandi market-price service."
        }), 502

    except ValueError:
        app.logger.exception("Invalid mandi API response")
        return jsonify({
            "success": False,
            "message": "The market-price service returned invalid data."
        }), 502

    except Exception:
        app.logger.exception("Unexpected live market-price error")
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while loading live market prices."
        }), 500


# TEST MYSQL CONNECTION
@app.route("/test-db", methods=["GET"])
def test_db():
    conn = None

    try:
        conn = get_db_connection()
        return "MySQL connected successfully!"

    except Error as e:
        return f"MySQL connection failed: {e}", 500

    finally:
        if conn and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    app.run(debug=True)
