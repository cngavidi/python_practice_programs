from pdf_assignment.mysql_connection import get_mysql_conn
from pdf_assignment.read_config import get_config_value

def delete_all_saved_questions():
    conn = get_mysql_conn()
    cursor = conn.cursor()
    query = get_config_value('mysql', 'delete_query_1')

    cursor.execute(query)
    if cursor.rowcount > 0:
        print('No rows deleted!')
    else:
        print('All rows deleted!')

    cursor.close()
    conn.close()

if __name__ == "__main__":
    delete_all_saved_questions()
