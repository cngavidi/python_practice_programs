import fnmatch
import os

from pdf_assignment.read_config import get_config_value


def process_pdf(input_filename, output_filename):
    try:
        with open(input_filename, "rb") as file:
            content = file.read()

        with open(output_filename, "wb") as file:
            file.write(content)
    except FileNotFoundError:
        print(f"Error: The file {input_filename} was not found.")
    except PermissionError:
        print(f"Error: Permission denied for file {input_filename}.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")


def find_pdf(directory):
    pdf_files_list = []
    for root, dirs, files in os.walk(directory):
        for found_filename in fnmatch.filter(files, '*.pdf'):
            pdf_files_list.append(os.path.join(root, found_filename))
    return pdf_files_list


if __name__ == '__main__':
    file_path = get_config_value('files', 'file_path')
    pdf_files = find_pdf(file_path)
    print(pdf_files)
    for filename in pdf_files:
        print(f'Processing file: {filename}')
        base_name = os.path.splitext(filename)[0]
        op_filename = f"{base_name}_output.txt"
        process_pdf(filename, op_filename)
