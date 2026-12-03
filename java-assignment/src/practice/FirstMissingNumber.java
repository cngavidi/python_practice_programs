package practice;

public class FirstMissingNumber {
    static int firstMissingPositive(int[] nums) {
        int n = nums.length;

        for (int i = 0; i < n; i++) {
            while (nums[i] > 0 && nums[i] <= n) {
                int target = nums[i] - 1;
                if (nums[target] == nums[i]) {
                    break; // Already in place, or a duplicate
                }

              int displaced = nums[target];
                nums[target] = nums[i];
                nums[i] = displaced;
            }
        }

        for (int i = 0; i < n; i++) {
            if (nums[i] != i + 1) {
                return i + 1;
            }
        }
        return n + 1;
    }

    public static void main(String[] args) {
        int[] a={3,4,6,2};
        System.out.println(firstMissingPositive(a));
    }
}
