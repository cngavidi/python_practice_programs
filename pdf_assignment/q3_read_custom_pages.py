import os
import sys

from pypdf import PdfReader

from read_config import get_config_value


def write_pdf(input_file, output_file, pages):
    if not os.path.exists(input_file):
        print(f"Error: The input file {input_file} does not exist.")
        return

    reader = PdfReader(input_file)
    try:
        with open(output_file, "w") as file:
            for page in pages:
                try:
                    page_number = int(page)
                    page_content = reader.pages[page_number].extract_text()
                    file.write(f"Page {page_number}:\n{page_content}\n\n")
                    print(f"\n\nStart Page {page_number}\n===================================================")
                    print(page_content)
                    print(f"End Page {page_number}\n===================================================")
                except (IndexError, ValueError):
                    print(f"Error: Invalid page number {page}")
    except FileNotFoundError:
        print(f"Error: The output file {output_file} cannot be created.")
    except Exception as e:
        print(f"An unexpected error occurred while writing the file: {e}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python q3_read_custom_pages.py <page_numbers>")
        sys.exit()

    input_file = get_config_value('files', 'input_file')
    output_file = get_config_value('files', 'output_file')

    output_dir = os.path.dirname(output_file)
    if not os.path.exists(output_dir):
        print(f"Error: The output directory {output_dir} does not exist.")
        return

    pages = sys.argv[1:]
    write_pdf(input_file, output_file, pages)


if __name__ == "__main__":
    main()
