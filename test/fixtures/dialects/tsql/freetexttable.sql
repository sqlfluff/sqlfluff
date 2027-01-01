/* T-SQL FREETEXTTABLE examples. */

SELECT FT_TBL.Description,
       KEY_TBL.RANK
FROM Production.ProductDescription AS FT_TBL
     INNER JOIN FREETEXTTABLE(
         Production.ProductDescription,
         Description,
         'perfect all-around bike'
     ) AS KEY_TBL
         ON FT_TBL.ProductDescriptionID = KEY_TBL.[KEY]
ORDER BY KEY_TBL.RANK DESC;

SELECT KEY_TBL.[KEY],
       KEY_TBL.RANK
FROM FREETEXTTABLE(Production.ProductDescription, *, @SearchWord, LANGUAGE N'English', 10) AS KEY_TBL;

SELECT KEY_TBL.[KEY]
FROM FREETEXTTABLE(
    Production.ProductDescription,
    (Description, CatalogDescription),
    N'high level of performance',
    5
) AS KEY_TBL;
