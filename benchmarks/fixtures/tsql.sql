-- T-SQL: a stored procedure with variables, control flow, TRY/CATCH and MERGE.
CREATE OR ALTER PROCEDURE dbo.usp_LoadDailySales
    @LoadDate DATE = NULL
AS
BEGIN
    SET NOCOUNT ON;

    IF @LoadDate IS NULL
        SET @LoadDate = CAST(DATEADD(DAY, -1, GETDATE()) AS DATE);

    BEGIN TRY
        BEGIN TRANSACTION;

        WITH src AS (
            SELECT
                s.StoreId,
                s.ProductId,
                SUM(s.Quantity) AS Quantity,
                SUM(s.Quantity * s.UnitPrice) AS Revenue
            FROM staging.Sales AS s WITH (NOLOCK)
            WHERE s.SaleDate = @LoadDate
            GROUP BY s.StoreId, s.ProductId
        )
        MERGE dbo.DailySales AS tgt
        USING src
            ON tgt.StoreId = src.StoreId
            AND tgt.ProductId = src.ProductId
            AND tgt.SaleDate = @LoadDate
        WHEN MATCHED THEN
            UPDATE SET tgt.Quantity = src.Quantity, tgt.Revenue = src.Revenue
        WHEN NOT MATCHED BY TARGET THEN
            INSERT (StoreId, ProductId, SaleDate, Quantity, Revenue)
            VALUES (src.StoreId, src.ProductId, @LoadDate, src.Quantity, src.Revenue);

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO
