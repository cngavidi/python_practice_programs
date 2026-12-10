package practice;

public interface DefaultMethods {

    default int add(int x, int y) {
        return x + y;
    }

    static int sub(int a, int b){
        return a-b;
    }
}
