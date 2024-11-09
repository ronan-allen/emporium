# ========================================
# ==       ======  =====  ====  ==  ====  =
# ==  ====  ====    ====  ====  ==  ====  =
# ==  ====  ===  ==  ===  ====  ==  ====  =
# ==  ===   ==  ====  ==  ====  ==  ====  =
# ==      ====  ====  ==   ==   ==        =
# ==  ====  ==        ===  ==  ===  ====  =
# ==  ====  ==  ====  ===  ==  ===  ====  =
# ==  ====  ==  ====  ====    ====  ====  =
# ==  ====  ==  ====  =====  =====  ====  =
# ========================================
#
# Script Name  : get_as.py
# Author       : Ronan Allen
# Date         : 10/10/2024
# Description  : This script will use IPs it's given and query ipinfo,io and show the ASN / Organization the IPs are allocted to.
#
# ========================================

import sys, requests
from collections import defaultdict

def get_ip_info(ip):
    try:
        response = requests.get(f"https://ipinfo.io/{ip}/json")
        return response.json() if response.status_code == 200 else None
    except Exception:
        return None

def process_ips(ips):
    ip_groups = defaultdict(list)
    for ip in ips:
        ip = ip.strip()
        if ip:
            ip_info = get_ip_info(ip)
            if ip_info and 'org' in ip_info:
                ip_groups[ip_info['org']].append(ip)
    if ip_groups:
        for org, ips in ip_groups.items():
            print(f"Organization/ASN: {org}")
            for ip in ips:
                print(f"  IP: {ip}")
    else:
        print("No data available for the IPs provided.")

def print_usage():
    print("Oops! Need to specify IPs or a file to read from.\n")
    print("Usage:\n  python script.py <file_path>\n  python script.py <space-separated-ips>\n")
    print("Example:\n  python script.py ips.txt\n  python script.py 192.168.1.1 8.8.8.8 8.8.4.4\n")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print_usage()
    else:
        if len(sys.argv) == 2 and sys.argv[1].endswith('.txt'):
            try:
                with open(sys.argv[1], 'r') as file:
                    process_ips(file.readlines())
            except FileNotFoundError:
                print(f"Error: File '{sys.argv[1]}' not found.")
        else:
            process_ips(sys.argv[1:])
