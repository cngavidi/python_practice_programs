from pdf_assignment.mysql_connection import get_mysql_conn
from pdf_assignment.read_config import get_config_value

def print_all_saved_questions():
    conn = get_mysql_conn()
    cursor = conn.cursor()
    query = get_config_value('mysql', 'select_query_1')

    cursor.execute(query)
    results = cursor.fetchall()

    for row in results:
        print(row)

    cursor.close()
    conn.close()

if __name__ == "__main__":
    print_all_saved_questions()