from circuit_file import circuit

@circuit
def is_working():
    print("im working fine")
    raise 


def main():
    for _ in range(3):
        is_working()


if __name__ == "__main__":
    main()
