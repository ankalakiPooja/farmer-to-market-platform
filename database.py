import mysql.connector

def get_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="#pooja2005",
        database="farmer_market"
    )