IF DB_ID(N'CompaniesHouse') IS NULL
    CREATE DATABASE CompaniesHouse;
GO
ALTER DATABASE CompaniesHouse SET RECOVERY SIMPLE;
GO

SELECT name, recovery_model_desc, compatibility_level
FROM sys.databases
WHERE name = N'CompaniesHouse';
GO