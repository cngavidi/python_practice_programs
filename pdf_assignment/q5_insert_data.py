import random
import re

from pdf_assignment.mysql_connection import get_mysql_conn
from pdf_assignment.q4_and_q6_read_regex_content import search_by_regex
from pdf_assignment.q5_print_saved_questions import print_all_saved_questions
from pdf_assignment.read_config import get_config_value


def insert_question(question, answer):
    conn = get_mysql_conn()
    cursor = conn.cursor()

    query = get_config_value('mysql', 'insert_query_1')
    cursor.execute(query + '(%s, %s)', (question.strip(), answer.strip()))
    conn.commit()

    if cursor.rowcount > 0:
        print('Question inserted successfully, All table data below!')
        print_all_saved_questions()
    else:
        print('Insert failed.')

    cursor.close()
    conn.close()


def main():
    input_file = get_config_value('files', 'input_file')

    search_key_num = str(random.randint(0, 9))
    search_key = 'search_' + search_key_num

    regex_key = get_config_value('search', search_key)
    print(f"Searching for {regex_key}")

    matches = search_by_regex(input_file, regex_key)
    match = re.search(r'\d+\.\s*(.*?)\n.*?Answer:\s*([A-D]\)\s*.*)', matches[0], re.DOTALL)

    if match:
        question: str = match.group(1)
        answer: str = match.group(2)
        insert_question(question, answer)


if __name__ == "__main__":
    main()
