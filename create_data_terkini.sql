DROP PROCEDURE IF EXISTS GenerateDataTerkini$$

CREATE PROCEDURE GenerateDataTerkini()
BEGIN
    DECLARE i INT DEFAULT 0;
    DECLARE start_date DATE;
    DECLARE random_date DATE;
    DECLARE random_camera VARCHAR(10);
    DECLARE random_hour INT;
    DECLARE random_minute INT;
    DECLARE random_second INT;
    DECLARE random_total_crossing INT;
    
    SET start_date = '2023-01-01';
    

    -- Loop untuk menginput 10.000 baris data
    WHILE i < 10000 DO
        -- Generate tanggal acak dalam rentang
        SET random_date = DATE_ADD(start_date, INTERVAL FLOOR(RAND() * (DATEDIFF(CURDATE(), start_date))) DAY);
        
        -- Generate jam acak
        SET random_hour = FLOOR(RAND() * 24);
        SET random_minute = FLOOR(RAND() * 60);
        SET random_second = FLOOR(RAND() * 60);

        -- Generate kamera acak
        SET random_camera = ELT(FLOOR(1 + (RAND() * 4)), 'CAM1', 'CAM2', 'CAM3', 'CAM4');

        -- Generate nilai acak untuk total_crossing
        SET random_total_crossing = FLOOR(1 + (RAND() * 1000));
        
        -- Masukkan data ke tabel data_terkini
        INSERT INTO data_terkini (waktu, durasi_penyebrangan, kamera, jumlah_penyebrang)
        VALUES (
            random_date,
            random_second,
            random_camera,
            random_total_crossing
        );

        SET i = i + 1;
    END WHILE;
END$$
