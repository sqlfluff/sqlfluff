/* T-SQL OPENDATASOURCE examples. */

SELECT GroupName, Name, DepartmentID
FROM OPENDATASOURCE('MSOLEDBSQL', 'Server=Seattle1;Database=AdventureWorks2022;TrustServerCertificate=Yes;Trusted_Connection=Yes;').HumanResources.Department
ORDER BY GroupName, Name;

SELECT *
FROM OPENDATASOURCE('SQLNCLI',
    'Data Source=London\Payroll;Integrated Security=SSPI')
    .AdventureWorks2022.HumanResources.Employee;

SELECT * FROM OPENDATASOURCE('Microsoft.Jet.OLEDB.4.0',
    'Data Source=C:\DataFolder\Documents\TestExcel.xls;Extended Properties=EXCEL 5.0')...[Sheet1$];

SELECT d.Name, h.BusinessEntityID
FROM OPENDATASOURCE('MSOLEDBSQL', 'Server=Seattle1;Trusted_Connection=Yes;').AdventureWorks2022.HumanResources.Department AS d
INNER JOIN HumanResources.EmployeeDepartmentHistory AS h
    ON d.DepartmentID = h.DepartmentID;
