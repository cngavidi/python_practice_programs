package practice;

import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.Predicate;
import java.util.function.Supplier;

public class FunctionalInterfaceTest {

    public static void main(String[] args) {

        Function<Integer, Integer> function = num -> num + 10;
        System.out.println(function.apply(5));

        Predicate<Integer> predicate = x -> x % 2 == 0;
        System.out.println(predicate.test(5));

        Consumer<String> consumer = x -> System.out.println("x value is: " + x);
        consumer.accept("5");

        Supplier<Double> supplier = Math::random;
        System.out.println(supplier.get());
    }
}
