from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey, Enum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import enum

# Подключение к PostgreSQL
DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/kval"

engine = create_engine(DATABASE_URL, echo=True)  # echo=True для отладки
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    phone = Column(String(20))
    login = Column(String(50), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)



class RepairRequest(Base):
    __tablename__ = "repair_requests"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    equipment_type = Column(String(100), nullable=False)
    model = Column(String(100))
    description = Column(Text)
    status = Column(String(100))
    priority = Column(Integer, default=2)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = relationship("User", backref="requests", foreign_keys=[client_id])
    assigned_operator_id = Column(Integer, ForeignKey("users.id"))
    assigned_master_id = Column(Integer, ForeignKey("users.id"))

    assigned_operator = relationship("User", foreign_keys=[assigned_operator_id])
    assigned_master = relationship("User", foreign_keys=[assigned_master_id])


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(Integer, ForeignKey("repair_requests.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    request = relationship("RepairRequest", back_populates="comments")
    user = relationship("User")


RepairRequest.comments = relationship("Comment", order_by=Comment.created_at, back_populates="request")


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(Integer, ForeignKey("repair_requests.id"), nullable=False)
    file_path = Column(String(255), nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    request = relationship("RepairRequest", back_populates="attachments")
    uploaded_by = relationship("User")


RepairRequest.attachments = relationship("Attachment", back_populates="request")



def init_db():
    Base.metadata.create_all(bind=engine)


def seed_data():
    session = SessionLocal()
    try:
        # === 1. Пользователи ===
        users_data = [
            (1, "Носов Иван Михайлович", "89210563128", "login1", "pass1", "Менеджер"),
            (2, "Ильин Александр Андреевич", "89535078985", "login2", "pass2", "Мастер"),
            (3, "Никифоров Иван Дмитриевич", "89210673849", "login3", "pass3", "Мастер"),
            (4, "Елисеев Артём Леонидович", "89990563748", "login4", "pass4", "Оператор"),
            (5, "Титов Сергей Кириллович", "89994563847", "login5", "pass5", "Оператор"),
            (6, "Григорьев Семён Викторович", "89219567849", "login11", "pass11", "Заказчик"),
            (7, "Сорокин Дмитрий Ильич", "89219567841", "login12", "pass12", "Заказчик"),
            (8, "Белоусов Егор Ярославович", "89219567842", "login13", "pass13", "Заказчик"),
            (9, "Суслов Михаил Александрович", "89219567843", "login14", "pass14", "Заказчик"),
            (10, "Васильев Вячеслав Александрович", "89219567844", "login15", "pass15", "Мастер"),
        ]

        for uid, fio, phone, login, pwd, role in users_data:
            user = session.query(User).filter_by(id=uid).first()
            if user:
                user.full_name, user.phone, user.login, user.password, user.role = fio, phone, login, pwd, role
            else:
                session.add(User(id=uid, full_name=fio, phone=phone, login=login, password=pwd, role=role))

        session.commit()

        # === 2. Заявки ===
        requests_data = [
            (1, 7, "Компьютер", "DEXP Aquilon O286", "Перестал работать", "В процессе ремонта", "2023-06-06", 2),
            (2, 8, "Компьютер", "DEXP Atlas H388", "Перестал работать", "В процессе ремонта", "2023-05-05", 3),
            (3, 9, "Ноутбук", "MSI GF76 Katana 11UC-879XRU черный", "Выключается", "Готова к выдаче", "2022-07-07", 3),
            (4, 8, "Ноутбук", "MSI Modern 15 B12M-211RU черный", "Выключается", "Новая заявка", "2023-08-02", None),
            (5, 9, "Принтер", "HP LaserJet Pro M404dn", "Перестала включаться", "Новая заявка", "2023-08-02", None),
        ]

        for rid, client_id, eq_type, model, desc, status, date_str, master_id in requests_data:
            created_at = datetime.strptime(date_str, "%Y-%m-%d")
            req = session.query(RepairRequest).filter_by(id=rid).first()
            if req:
                req.client_id, req.equipment_type, req.model, req.description, req.status, req.created_at, req.assigned_master_id = \
                    client_id, eq_type, model, desc, status, created_at, master_id
            else:
                session.add(RepairRequest(
                    id=rid,
                    client_id=client_id,
                    equipment_type=eq_type,
                    model=model,
                    description=desc,
                    status=status,
                    created_at=created_at,
                    assigned_master_id=master_id
                ))

        session.commit()

        # === 3. Комментарии ===
        comments_data = [
            (1, "Интересно...", 2, 1),
            (2, "Будем разбираться!", 3, 2),
            (3, "Сделаем всё на высшем уровне!", 3, 3),
        ]

        for cid, text, user_id, req_id in comments_data:
            comm = session.query(Comment).filter_by(id=cid).first()
            if comm:
                comm.text, comm.user_id, comm.request_id = text, user_id, req_id
            else:
                session.add(Comment(id=cid, text=text, user_id=user_id, request_id=req_id))

        session.commit()
        print("✅ Данные загружены: 10 пользователей, 5 заявок, 3 комментария.")

    except Exception as e:
        session.rollback()
        print("❌ Ошибка:", e)
        raise
    finally:
        session.close()

if __name__ == "__main__":
    init_db()
    seed_data()