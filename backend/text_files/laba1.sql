---------------------------------------------------
---                   Adress                    ---
---------------------------------------------------
CREATE TABLE Adress ( 
	ID_address           INT NOT NULL  PRIMARY KEY  ,
	post_index           TEXT NOT NULL    ,
	subject              CHAR(40) NOT NULL    ,
	city                 CHAR(20) NOT NULL    ,
	street               TEXT     ,
	house                TEXT     
 );

---------------------------------------------------
---                    Agent                    ---
---------------------------------------------------
CREATE TABLE Agent ( 
	ID_agent             INT NOT NULL  PRIMARY KEY  ,
	FIO                  CHAR(40) NOT NULL    ,
	contact_title        TEXT NOT NULL    ,
	contact_phone        CHAR(15)     
 );

---------------------------------------------------
---                  Contract                   ---
---------------------------------------------------
CREATE TABLE Contract ( 
	ID_contract          INT NOT NULL  PRIMARY KEY  ,
	contact_name         TEXT NOT NULL    ,
	date_start           DATE NOT NULL DEFAULT sysdate   ,
	date_finish          DATE     ,
	status               CHAR(10)     
 );

---------------------------------------------------
---                    Guest                    ---
---------------------------------------------------
CREATE TABLE Guest ( 
	ID_guest             INT NOT NULL  PRIMARY KEY  ,
	FIO                  CHAR(40) NOT NULL    ,
	date_born            DATE NOT NULL    ,
	contact_phone        CHAR(15)     ,
	seria_pasport        CHAR(4) NOT NULL    ,
	number_pasport       CHAR(6) NOT NULL    ,
	who_gave             CHAR(30) NOT NULL    ,
	date_issue           DATE NOT NULL    ,
	registration         CHAR(100) NOT NULL    ,
	citizenship          CHAR(15) NOT NULL    
 );

---------------------------------------------------
---                 Requisites                  ---
---------------------------------------------------
CREATE TABLE Requisites ( 
	ID_requisites        INT NOT NULL  PRIMARY KEY  ,
	fk_contragent        TEXT NOT NULL    ,
	requisites_score     CHAR(20) NOT NULL    ,
	name_bank            CHAR(200)     ,
	BIK                  CHAR(9) NOT NULL    ,
	correspondent_scope  CHAR(20) NOT NULL    
 );

---------------------------------------------------
---                 Contragent                  ---
---------------------------------------------------
CREATE TABLE Contragent ( 
	ID_contragent        INT NOT NULL  PRIMARY KEY  ,
	code_company         TEXT NOT NULL    ,
	company_name         TEXT NOT NULL    ,
	short_company_name   TEXT     ,
	branch               TEXT     ,
	OGRN                 TEXT NOT NULL    ,
	INN                  TEXT NOT NULL    ,
	KPP                  TEXT NOT NULL    ,
	contact_phone        CHAR(15)     ,
	contact_email        TEXT     ,
	fk_agent             INT NOT NULL    ,
	fk_contact           INT NOT NULL    ,
	fk_address           INT NOT NULL    ,
	fk_correspondenceAddress INT NOT NULL    ,
	fk_requisites        INT NOT NULL    ,
	CONSTRAINT unq_Контрагент_fk_agent UNIQUE ( fk_agent ),
	CONSTRAINT unq_Контрагент_fk_contact UNIQUE ( fk_contact ),
	FOREIGN KEY ( fk_agent ) REFERENCES Agent( ID_agent )  ,
	FOREIGN KEY ( fk_contact ) REFERENCES Contract( ID_contract )  ,
	FOREIGN KEY ( fk_address ) REFERENCES Adress( ID_address )  ,
	FOREIGN KEY ( fk_correspondenceAddress ) REFERENCES Adress( ID_address )  ,
	FOREIGN KEY ( fk_requisites ) REFERENCES Requisites( ID_requisites )  
 );

CREATE UNIQUE INDEX unq_fk_agent ON Contragent ( fk_agent );

CREATE UNIQUE INDEX unq_fk_contact ON Contragent ( fk_contact );

---------------------------------------------------
---                    Payee                    ---
---------------------------------------------------
CREATE TABLE Payee ( 
	ID_payee             INT NOT NULL  PRIMARY KEY  ,
	fk_guest             CHAR(30) NOT NULL    ,
	is_contragent        NUMERIC NOT NULL    ,
	fk_contragent        TEXT NOT NULL    ,
	FOREIGN KEY ( fk_guest ) REFERENCES Guest( ID_guest )  ,
	FOREIGN KEY ( fk_contragent ) REFERENCES Contragent( ID_contragent )  
 );

---------------------------------------------------
---                   Service                   ---
---------------------------------------------------
CREATE TABLE Service ( 
	ID_service           INT NOT NULL  PRIMARY KEY  ,
	name                 CHAR(30) NOT NULL    ,
	type_services        CHAR(30)     ,
	discription          CHAR(100)     ,
	cost                 MONEY     
 );

---------------------------------------------------
---                    Tarif                    ---
---------------------------------------------------
CREATE TABLE Tarif ( 
	ID_tarif             INT NOT NULL  PRIMARY KEY  ,
	cost                 INT     ,
	date_start_tarif     DATE NOT NULL DEFAULT sysdate   ,
	date_finisg_tarif    DATE     ,
	conditions           CHAR(100)     
 );

---------------------------------------------------
---                    Room                     ---
---------------------------------------------------
CREATE TABLE Room ( 
	ID_room              INT NOT NULL  PRIMARY KEY  ,
	number_room          INT NOT NULL    ,
	count_bed            INT NOT NULL    ,
	tarif                MONEY NOT NULL    ,
	CONSTRAINT unq_Комната_rate UNIQUE ( tarif ),
	FOREIGN KEY ( tarif ) REFERENCES Tarif( ID_tarif )  
 );

CREATE UNIQUE INDEX unq_rate ON Room ( tarif );

---------------------------------------------------
---                     Bed                     ---
---------------------------------------------------
CREATE TABLE Bed ( 
	ID_bed               INT NOT NULL  PRIMARY KEY  ,
	fk_room              INT NOT NULL    ,
	number_bed           INT NOT NULL    ,
	CONSTRAINT "unq_Койка-место_number_room" UNIQUE ( fk_room ),
	FOREIGN KEY ( fk_room ) REFERENCES Room( ID_room )  ON UPDATE CASCADE
 );

CREATE UNIQUE INDEX unq_number_room ON Bed ( fk_room );

---------------------------------------------------
---                   Booking                   ---
---------------------------------------------------
CREATE TABLE Booking ( 
	ID_booking           INT NOT NULL  PRIMARY KEY  ,
	fk_guest             INT NOT NULL    ,
	fk_bed               INT NOT NULL    ,
	date_start_bookig    DATE NOT NULL DEFAULT sysdate   ,
	date_finish_booking  DATE NOT NULL DEFAULT sysdate   ,
	status               CHAR(15)     ,
	FOREIGN KEY ( fk_guest ) REFERENCES Guest( ID_guest ) ON DELETE CASCADE ON UPDATE CASCADE,
	FOREIGN KEY ( fk_bed ) REFERENCES Bed( ID_bed )  
 );

---------------------------------------------------
---                 Settlement                  ---
---------------------------------------------------
CREATE TABLE Settlement ( 
	ID_settlement        INT NOT NULL  PRIMARY KEY  ,
	fk_booking           INT NOT NULL    ,
	date_start_settlement DATETIME NOT NULL DEFAULT systimestamp   ,
	date_finish_settlement DATETIME     ,
	count_night          INT     ,
	fk_services          MONEY NOT NULL    ,
	CONSTRAINT unq_Проживание_fk_guest UNIQUE ( fk_booking ),
	FOREIGN KEY ( fk_booking ) REFERENCES Booking( ID_booking ) ON DELETE CASCADE ,
	FOREIGN KEY ( fk_services ) REFERENCES Service( ID_service )  
 );

CREATE UNIQUE INDEX unq_fk_guest ON Settlement ( fk_booking );

---------------------------------------------------
---                   Payment                   ---
---------------------------------------------------
CREATE TABLE Payment ( 
	ID_payment           INT NOT NULL  PRIMARY KEY  ,
	fk_stay              INT NOT NULL    ,
	date_pay             DATETIME NOT NULL DEFAULT systimestamp   ,
	summ                 MONEY NOT NULL    ,
	type_pay             CHAR(15) NOT NULL    ,
	fk_payee             INT NOT NULL    ,
	status               TEXT     ,
	FOREIGN KEY ( fk_payee ) REFERENCES Payee( ID_payee )  ,
	FOREIGN KEY ( fk_stay ) REFERENCES Settlement( ID_settlement )  
 );

