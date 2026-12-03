package practice;

public class StripTest {
    public static void main(String[] args) {
        String str = "  \u2003hello\u2003  ";
        String result = str.strip();
        System.out.println(result);
    }
}
