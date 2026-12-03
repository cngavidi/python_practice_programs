from read_config import get_config_value


def read_pdf(filename):
    try:
        with open(filename, "rb") as file:
            content = file.read()
            return content
    except FileNotFoundError:
        print(f"Error: The file {filename} was not found.")
        return None
    except Exception as e:
        print(f"An unexpected error occurred while reading the file: {e}")
        return None

def write_pdf(filename, output_filename):
    try:
        file_content = read_pdf(filename)
        if file_content is None:
            return
        with open(output_filename, "wb") as file:
            file.write(file_content)
            print(f"The file {output_filename} was successfully written.")
    except Exception as e:
        print(f"An unexpected error occurred while writing the file: {e}")

if __name__ == "__main__":
    input_file = get_config_value('files', 'input_file')
    output_file = get_config_value('files', 'output_file')
    write_pdf(input_file, output_file)


