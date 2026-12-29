"""最小的普通生成器示例。"""


def return_numbers():
    """return 一次性交出一个完整列表。"""
    return [1, 2, 3]


def yield_numbers():
    """yield 每次交出一个数字。"""
    for number in range(1, 4):
        print(f"生成器准备交出: {number}")
        yield number
        print(f"生成器恢复执行: {number}")


if __name__ == "__main__":
    print("return 的结果:", return_numbers())

    print("\nyield 的结果:")
    generator = yield_numbers()
    print(generator)
    # for number in yield_numbers():
    #     print(f"消费者收到: {number}")
