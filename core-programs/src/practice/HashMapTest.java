package practice;

import java.util.HashMap;
import java.util.Hashtable;

public class HashMapTest {

    public static void main(String[] args) {

        HashMap<String, String> hm = new HashMap<>();
        hm.put(null, "admin");
        System.out.println(hm.get(null));

        Hashtable<String, String> ht = new Hashtable<>();
        ht.put("", "employee");
        System.out.println(ht.get(""));

    }
}
