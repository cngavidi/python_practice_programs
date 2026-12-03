import mysql.connector

from pdf_assignment import read_config


def get_mysql_conn():
    conn = mysql.connector.connect(
        host="sql.freedb.tech",
        user="freedb_gavidi",
        password=read_config.get_config_value("mysql", "password"),
        database="freedb_python_mysql_db",
        port=3306
    )
    return conn
