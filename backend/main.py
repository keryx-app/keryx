import requests
from xml.etree import ElementTree

url = "https://news.google.com/rss/search?q=site%3Areuters.com&hl=en-US&gl=US&ceid=US%3Aen"


def read_rss():
    response = requests.get(url)

    if response.status_code == 200:
        rss_feed = response.text
        # parse the RSS feed using xml.etree.ElementTree
        root = ElementTree.fromstring(rss_feed)
        entries = root.findall(".//item")
        if len(entries) > 0:
            title = entries[0].find("title")
            if title is not None:
                print(title.text)
            else:
                print("No title found in the first entry")
        else:
            print("No entry found in the RSS feed")
    else:
        print("Failed to get RSS feed. Status code:", response.status_code)


if __name__ == "__main__":
    read_rss()
