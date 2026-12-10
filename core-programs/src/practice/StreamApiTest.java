package practice;

import java.util.List;
import java.util.stream.Collectors;

public class StreamApiTest {
    public static void main(String[] args) {

        List<String> list = List.of("one", "two", "three", "four", "five", "six", "seven");
        list.stream().map(String::toUpperCase).forEach(System.out::println);

        System.out.println("GroupBy: ");
        list.stream().
                collect(Collectors.groupingBy(String::length))
                .forEach((x, y) -> System.out.println(x + ":" + y));

        list.parallelStream().forEach(System.out::println);
        list.forEach(x -> System.out.println("forEach: " + x));

    }
}
