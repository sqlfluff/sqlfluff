/* T-SQL CONTAINS and FREETEXT full-text predicates. */

SELECT Name, Color
FROM Production.Product
WHERE CONTAINS(Name, 'Mountain');

SELECT Name, Color
FROM Production.Product
WHERE CONTAINS((Name, Color), 'Red');

SELECT Name
FROM Production.Product
WHERE CONTAINS(*, '"chain*" OR "full*"');

SELECT Description
FROM Production.ProductDescription
WHERE CONTAINS(Description, @SearchWord);

SELECT Description
FROM Production.ProductDescription
WHERE CONTAINS(Description, N'Aluminum AND spindle', LANGUAGE N'English');

SELECT Title
FROM Production.Document
WHERE CONTAINS(PROPERTY(Document, 'Title'), 'Maintenance OR Repair');

SELECT Comments
FROM Production.ProductReview
WHERE NOT CONTAINS(Comments, 'NEAR((bike, control), 10, TRUE)')
    AND ProductID = 709;

SELECT Title
FROM Production.Document
WHERE FREETEXT(Document, 'vital safety components');

SELECT Description
FROM Production.ProductDescription
WHERE FREETEXT((Description, CatalogDescription), @SearchWord, LANGUAGE 1033);

SELECT Name
FROM Production.Product
WHERE FREETEXT(*, 'red bike');
