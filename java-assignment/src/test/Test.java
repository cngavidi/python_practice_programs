package test;

import java.util.Optional;

public class Test {

    String name;
    Address address;


    public static void main(String[] args) {
        Test test = new Test();
        Address address = new Address();
       // address.setCity(null);

        String city = test.address.city;

        String op = Optional.ofNullable(city).orElse("City is Empty");
        System.out.println(op);

    }

}
