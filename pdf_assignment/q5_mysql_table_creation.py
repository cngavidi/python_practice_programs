from mysql_connection import get_mysql_conn
from pdf_assignment.read_config import get_config_value

conn = get_mysql_conn()
cursor = conn.cursor()
cursor.execute(get_config_value('mysql', 'create_query_1'))
conn.commit()
cursor.close()
conn.close()
