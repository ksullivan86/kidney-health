# 63 · Photos of pantry items

| | |
|---|---|
| Status | Built 2026-12-26. |
| Owner's words | "for the pantry it would be nice to have photos for the items, if you are unable to auto grab them we could add an option to take a photo for display" and "then it should show the photos in the pantry and maybe elsewhere it would make since" (2026-12-26) |
| Builds on | The pantry (note 41), the Kitchen's pantry page (note 55), barcodes ([note 03](03-barcode-and-photo.md)). |

## 1. Where a photo comes from

1. **The person's own.** They take it, or pick a saved one. It always wins.
2. **The product's, from Open Food Facts**, when the item or its food has a barcode and the person turned on **Also use Open Food Facts**.
   With the switch off, that site is not asked and its photos are not shown (owner, 2026-12-26: not picked means never used).

USDA FoodData Central's published fields have no photos (checked 2026-12-26). So with only USDA on, a person takes their own.

## 2. Screens

* **Kitchen → Pantry**: each card has its photo. A tap opens it, to retake, replace or remove it. An item with no photo has a camera
  button, which opens the camera in the same tap. Closing the camera leads to **Use a saved photo**.
* **The item's form**: the same buttons. The photo is kept with **Save**.
* **Elsewhere**, only for a food that has a photo: Today, food search, Add food, the pantry sheet and the shopping list. There is no
  empty box and no button there.

## 3. Rules

* No photo of this feature goes to an AI, on the server or in a cloud, and none is sent to Open Food Facts.
* The page redraws a photo as a JPEG of at most 400 px, which drops where and when it was taken. The server checks it again
  (`app/imagecheck.py`), takes at most 120 kB and removes any metadata left.
* A photo belongs to its item. Whoever may see the item may see the photo, so a household shares them. Anyone else gets 404.
* A product photo is fetched only from `images.openfoodfacts.org`, over HTTPS, at an address with the shape of that product's front
  photo. It goes through the SSRF-checked transport, has a size limit and passes the same check as an upload.
* Only the barcode is sent. The server fetches a photo once for everyone and looks again after 30 days when there was none.
* Fetching uses what is spare in the server's Open Food Facts allowance and always leaves room for scans. After a failure it pauses.
* Removing a product photo hides it for that item only.
* Photos are sent to the page inside JSON, a few at a time, so the demo, the web app and the iPhone app use the same routes. The page
  keeps them while it is open. An id is made from the picture, so a new photo has a new id.

## 4. Credit

Open Food Facts photos are under CC BY-SA 3.0, as its image server states. The photo's panel names the source and the licence and links
to the product's page. The app only makes the photo smaller on screen.

## 5. Data

Schema step 69. `pantry_photos` has one row per item: the photo, or an empty one when the product's photo is hidden. `product_photos` has
one row per barcode, with no record of who asked. Photos are in the server's backup. They are not in a person's export file.

An iPhone with no server keeps the person's own photos on the phone. It fetches no product photos.
