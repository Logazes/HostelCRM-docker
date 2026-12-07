import sqlalchemy as sql


def _commit(session):
    """Commit when given a real Session; callers may also manage a transaction."""
    session.commit()


def check_duplicate(session, entity, **kwargs):
    statement = sql.select(entity).filter_by(**kwargs)
    result = session.execute(statement).scalars().first()
    if result is not None:
        print(f"\n[log] Запись с параметрами существует:\n{result}")
        return result
    return create_record(session, entity, **kwargs)


def create_record(session, entity, **kwargs):
    record = entity(**kwargs)
    session.add(record)
    _commit(session)
    print(f"\n[log] Запись с параметрами была создана\n{record}")
    return record


def read_record(session, entity, attribute, value):
    statement = sql.select(entity).where(attribute == value)
    result = session.execute(statement).scalars().first()
    print(f"\n[log] Запись с параметрами была прочитана\n{statement}")
    return result


def update_record(session, entity, attribute, value, **kwargs):
    statement = sql.select(entity).where(attribute == value)
    result = session.execute(statement).scalars().first()
    if result is None:
        return None
    for key, new_value in kwargs.items():
        if not hasattr(result, key):
            raise AttributeError(f"{entity.__name__} не содержит атрибут {key}")
        setattr(result, key, new_value)
    _commit(session)
    print(f"\n[log] Запись с параметрами была обновлена\n{result}")
    return result


def delete_record(session, entity, attribute, value):
    statement = sql.select(entity).where(attribute == value)
    result = session.execute(statement).scalars().first()
    if result is None:
        return False
    session.delete(result)
    _commit(session)
    print(f"\n[log] Запись с параметрами была удалена\n{result}")
    return True
