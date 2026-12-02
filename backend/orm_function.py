import sqlalchemy as sql
import sqlalchemy_orm as orm
from db_engine import Session

def check_duplicate(Session, Entity, **kwargs):
    statement = sql.select(Entity).filter_by(**kwargs)
    result = Session.execute(statement).scalars().first()

    if result:
        print(f"\n[log] Запись с параметрами существует: \n{Entity(**kwargs)}")
        return result
    else:
        create_record(Session, Entity, **kwargs)
        return result


def create_record(Session, Entity, **kwargs):
    # Создаем запись с определенным набором аргументов
    statement = Entity(**kwargs)
    Session.add(statement)
    print(f"\n [log] Запись с параметрами была создана \n{statement}")

def read_record(Session, Entity, attribute, value):
    # Читаем запись
    statement = sql.select(Entity).where(attribute == value)
    result = Session.scalars(statement).first
    print(f"\n [log] Запись с параметрами была прочитана \n{statement}")
    return result

def update_record(Session, Entity, attribute, value, **kwargs):
    # в выбранной записи записываем новые значения
    statement = sql.select(Entity).where(attribute == value)
    result = Session.scalars(statement).first

    if result:
        for key, value in kwargs.items():
            if hasattr(result, key): # есть ли у модели атрибут
                setattr(result, key, value)
                print(f"\n [log] Запись с параметрами была обновлена \n{statement}")

def delete_record(Session, Entity, attribute, value):
    # удаляем запись с определенным атрибутом
    statement = sql.select(Entity).where(attribute == value)
    result = Session.sclars(statement).first
    Session.delete(result)
    print(f"\n [log] Запись с параметрами была удалена \n{statement}")
