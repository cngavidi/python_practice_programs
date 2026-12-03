package practice;

import java.util.Optional;

public class OptionalAndDefaultTest {
    public static void main(String[] args) {
        Optional<String> opt = Optional.ofNullable(null);
        System.out.println(opt.orElse("Take it"));

        Optional<String> name = Optional.of("Bob");

        // ifPresent
        name.ifPresent(n -> System.out.println("Found: " + n));

        // isPresent() - returns boolean
        if (name.isPresent()) {
            System.out.println("Length: " + name.get().length());
        }
    }
}
