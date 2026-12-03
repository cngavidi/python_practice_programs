import random
import re

from pypdf import PdfReader

from read_config import get_config_value


def read_pdf_text(pdf_path):
    reader = PdfReader(pdf_path)
    text = ""

    for page in reader.pages:
        text += page.extract_text() + "\n"

    return text


def extract_questions(text):
    pattern = r"\d+\..*?Answer:.*?(?=\n\d+\.|\Z)"
    questions = re.findall(pattern, text, re.DOTALL)

    return questions


def search_by_regex(pdf_path, regex):
    text = read_pdf_text(pdf_path)
    questions = extract_questions(text)

    results = []

    for q in questions:
        if re.search(regex, q):
            results.append(q)

    return results


def get_subtopic(pdf_path, subtopic):
    text = read_pdf_text(pdf_path)

    chapter_match = re.search(r'\d+', subtopic)

    if chapter_match:
        chapter_no = chapter_match.group()
        pattern = rf"(Chapter\s+{chapter_no}:.*?)(?=Chapter\s+\d+:|\Z)"
    else:
        pattern = rf"(Chapter\s+\d+:\s*{re.escape(subtopic)}.*?)(?=Chapter\s+\d+:|\Z)"

    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)

    if match:
        return match.group(1)

    return "Subtopic not found."


def main():
    input_file = get_config_value('files', 'input_file')
    regex_patterns = ['search_0', 'search_1', 'search_2']

    choice = input("Enter 1 for regex search or 2 for subtopic search: ")
    if choice == "1":

        for regex_key in regex_patterns:
            regex_pattern = get_config_value('search', regex_key)
            if regex_pattern is None:
                print(f"Error: Could not retrieve regex value for {regex_key} from configuration.")
                continue

            matches = search_by_regex(input_file, regex_pattern)

            if matches:
                print(f"\nMatches found for ={regex_pattern}:")
                for match in matches:
                    print(match)
            else:
                print(f"No matches found for ={regex_pattern}.")

    elif choice == "2":
        chapter_no = str(random.randint(1, 5))

        print(f"Searching for Chapter No {chapter_no}")
        result = get_subtopic(input_file, "Chapter " + chapter_no)
        print("\n----------------------------------------------")
        print(result)


if __name__ == "__main__":
    main()
