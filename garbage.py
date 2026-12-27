# This is a sample Python script.

# Press ⌃R to execute it or replace it with your code.
# Press Double ⇧ to search everywhere for classes, files, tool windows, actions, and settings.

# See PyCharm help at https://www.jetbrains.com/help/pycharm/

# -*- coding: UTF-8 -*-

import argparse
import os
import shutil
import platform

garbage = ["更多精彩套图视频下载尽在",
           "更多精彩套图与视频尽在",
           '关于资源二次加压',
           '会员站,美图触手可及',
           '精选优惠券低至一折',
           '美图控',
           '艾萌网',
           '务必查看',
           '福利图库',
           '游戏设置成中文方法-看一下',
           '套图吧说明',
           '套图吧网址发布页',
           "资源来自于美图阁",
           "logo.png",
           '重要必须看',
           '更多精彩套图视频下载尽在 美图阁',
           '务必收藏',
           '聚 合 全 網 H 直 播',
           '社 區 最 新 情 報',
           '最 新 位 址 獲 取',
           'x u u 6 2 . c o m',
           '欢迎添加我为好友',
           '好用代理',
           '好用的梯子',
           '写真图库',
           '资源目录',
           '更多优质资源',
           '来了就能下载和观看！纯免费！',
           '论坛介绍',
           '永久地址',
           'Thumbs.db',
           '最新地址',
           'huachishe.com 花痴社回家的路',
           '一个主发合集资源的宝藏网站-花痴社',
           '电脑PC点击访问最新地址ecytt.vip',
           '【来了就能下载和观看！纯免费！】',
           '【来了就能下载和观看的论坛，纯免费！】',
           '【老王论坛介绍】',
           '【老王论坛永久地址发布页】',
           '【永久地址发布页】',
           '获取最新地址及APP请发邮箱自动获取',
           '最新地址及APP请发邮箱自动获取！！！',
           'banyunshe.com--来自搬运社',
           '【来了就能下载和观看！纯免费！】',
           '更多国模资源',
           '更多的免费资源',
           '【论坛介绍】',
           '空的.txt',
           'coser福利社',
           '百G超大资源合集专区-花痴社',
           '【必看】街拍站最新网址找回',
           '图集网站永久发布页',
           '电脑PC点击访问最新地址ecytt.vip',
           '【必看】街拍站最新网址找回',
           '游戏动漫资源网站',
           '电脑PC点击访问最新地址ecytt.vip',
           '地址发布页',
           '欢迎关注我的公众号']


def is_garbage(file_name):
    for garbage_name in garbage:
        if file_name.count(garbage_name) > 0:
            return True
    return False


def is_empty_folder(path):
    if not os.path.isdir(path):
        return False

    count = 0
    files = os.listdir(path)
    for file in files:
        if str(file) != '.DS_Store':
            count += 1

    if count == 0:
        return True

    return False


def delete_garbage_if_indeed(file_name):
    if not os.path.exists(file_name):
        return

    if is_garbage(file_name):
        print("Delete garbage file " + file_name)
        try:
            os.remove(file_name)
        except Exception as e:
            print("The except is %s" % e)

    if is_empty_folder(file_name):
        print("Delete garbage folder " + file_name)
        try:
            shutil.rmtree(file_name)
        except Exception as e:
            print("The except is %s" % e)

def cal_base_path():
    global base_path
    global readed_folder
    system = platform.platform()
    if system.lower().__contains__('macos'):
        base_path = '/Users/michaelliu/Downloads'
        readed_folder = '/Users/michaelliu/Downloads/readed/'
    if system.lower().__contains__('windows'):
        base_path = 'z://'
        readed_folder = 'z://readed/'
    if system.lower().__contains__('linux'):
        base_path = '/mnt/nas_nfs/'
        readed_folder = '/mnt/nas_nfs/readed/'

def scan_roots():
    cal_base_path()
    yield readed_folder
    if platform.system() == 'Windows':
        yield os.path.join(os.path.expanduser('~'), 'Downloads')


def filing(scan_only=False):
    for folder in scan_roots():
        is_readed = folder == readed_folder
        matches = 0
        for root, dirs, files in os.walk(folder, onerror=print):
            for file in files:
                path = os.path.join(root, file)
                # 下载目录只匹配文件名，避免父目录命中时误删整个目录的内容。
                if not is_garbage(path if is_readed else file):
                    continue
                matches += 1
                if scan_only:
                    print(path)
                else:
                    delete_garbage_if_indeed(path)

            if not scan_only and is_readed:
                for directory in dirs:
                    delete_garbage_if_indeed(os.path.join(root, directory))
        print(f'{folder}: {matches} matching files')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scan', action='store_true', help='仅列出匹配文件，不删除')
    filing(scan_only=parser.parse_args().scan)

if __name__ == "__main__":
    main()
