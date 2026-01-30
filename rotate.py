import os
from PIL import Image
import sys


def rotate_images(folder_path, rotation_type):
    """
    批量旋转文件夹中的图片

    参数:
    folder_path: 图片所在文件夹路径
    rotation_type: 旋转类型，1为逆时针90°，2为顺时针90°
    """
    # 检查文件夹是否存在
    if not os.path.isdir(folder_path):
        print(f"错误：文件夹 '{folder_path}' 不存在！")
        return

    # 支持的图片格式
    image_extensions = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff')

    # 遍历文件夹中的所有文件
    for filename in os.listdir(folder_path):
        # 检查文件是否为图片
        if filename.lower().endswith(image_extensions):
            file_path = os.path.join(folder_path, filename)

            try:
                # 打开图片
                with Image.open(file_path) as img:
                    # 根据选择进行旋转
                    if rotation_type == 1:
                        # 逆时针旋转90°
                        rotated_img = img.rotate(90, expand=True)
                    else:
                        # 顺时针旋转90°
                        rotated_img = img.rotate(-90, expand=True)

                    # 保存旋转后的图片，覆盖原文件
                    rotated_img.save(file_path)
                    print(f"已旋转: {filename}")

            except Exception as e:
                print(f"处理 {filename} 时出错: {str(e)}")

    print("批量旋转完成！")


def main():
    print("图片批量旋转工具")
    print("=" * 20)

    # 获取用户输入的文件夹路径
    folder_path = input("请输入图片所在的文件夹路径: ").strip()

    # 显示旋转选项
    print("\n请选择旋转方式:")
    print("1. 逆时针旋转90°")
    print("2. 顺时针旋转90°")

    # 获取用户选择
    while True:
        choice = input("请输入选项 (1 或 2): ").strip()
        if choice in ['1', '2']:
            rotation_type = int(choice)
            break
        else:
            print("无效输入，请输入 1 或 2")

    # 执行旋转操作
    print("\n开始处理图片...")
    rotate_images(folder_path, rotation_type)


if __name__ == "__main__":
    # 确保中文显示正常
    try:
        import matplotlib

        matplotlib.rcParams["font.family"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
    except:
        pass

    main()