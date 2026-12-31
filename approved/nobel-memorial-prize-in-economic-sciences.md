# Nobel Memorial Prize in Economic Sciences

The Nobel Memorial Prize in Economic Sciences, officially the Sveriges Riksbank Prize in Economic Sciences in Memory of Alfred Nobel (Swedish: Sveriges riksbanks prise i ekonomisk vetenskap till Alfred Nobels minne), is an economics award administered by the Nobel Foundation.

The award was established in 1968 by an endowment "in perpetuity" from Sweden's central bank, Sveriges Riksbank, to commemorate the bank's 300th anniversary.

Although not one of the five Nobel Prizes which were established by Alfred Nobel's will in 1895, it is commonly referred to as the Nobel Prize in Economics. 

```dataview
TABLE WITHOUT ID file.link AS Laureate, economics_nobel_year AS Year
FROM "Notes"
WHERE !canonical_note AND contains(award_links, link("Notes/Nobel Memorial Prize in Economic Sciences"))
SORT economics_nobel_year ASC, file.name ASC
```
