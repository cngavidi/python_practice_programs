package practice;

import java.util.List;
import java.util.Spliterator;

public class FlatMapAndMapTest {

    public static void main(String[] args) {

        List<String> list = List.of("one", "two", "three", "four", "five", "six", "seven");

        Spliterator<String> sp = list.spliterator();
       // Spliterator<String> sp1 = sp.trySplit();
        sp.forEachRemaining(x -> System.out.println("sp1: " + x));
       // sp1.forEachRemaining(x -> System.out.println("sp2: " + x));

        List<String> list0 = List.of("four", "five", "six", "seven");
        List<String> list1 = List.of("eight", "nine", "ten");
        List<String> list2 = List.of("one", "two", "three");

        List<List<String>> mapL = List.of(list0, list1, list2);
        list.stream().map(x -> x + " is mapped").forEach(System.out::println);

        mapL.stream().flatMap(List::stream).map(x -> x + " flat mapped").forEach(System.out::println);
    }

}
