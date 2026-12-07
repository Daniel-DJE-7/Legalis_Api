from collections import defaultdict
from getpass import getpass

from sqlalchemy import text

from src.db.db import engine
from src.models.account import AccountModel
from src.security import verify_password


def migrate_accounts():

    with engine.begin() as connection:

        # Impedir modificaciones concurrentes durante la migración
        connection.execute(text("""
            LOCK TABLE users IN ACCESS EXCLUSIVE MODE
        """))

        # Obtener los usuarios existentes
        users = connection.execute(text("""
            SELECT
                id,
                LOWER(TRIM(email)) AS email,
                password,
                identity_card,
                account_type::text AS account_type,
                is_active
            FROM users
            ORDER BY id
        """)).mappings().all()

        if not users:
            raise RuntimeError("No se encontraron usuarios.")

        # Agrupar perfiles por correo y documento
        groups = defaultdict(list)

        emails = {}
        identities = {}

        for user in users:

            email = user["email"]
            identity = user["identity_card"]

            if not email or not identity:
                raise RuntimeError(
                    f"Datos incompletos en usuario {user['id']}"
                )

            if email in emails and emails[email] != identity:
                raise RuntimeError("Conflicto de correo electrónico.")

            if identity in identities and identities[identity] != email:
                raise RuntimeError("Conflicto de documento.")

            emails[email] = identity
            identities[identity] = email

            groups[(email, identity)].append(user)

        # Validar los perfiles antes de modificar las tablas
        for profiles in groups.values():

            roles = [
                profile["account_type"].lower()
                for profile in profiles
            ]

            if len(profiles) > 2 or len(roles) != len(set(roles)):
                raise RuntimeError("Perfiles duplicados.")

            if any(role not in ("client", "lawyer") for role in roles):
                raise RuntimeError("Tipo de perfil desconocido.")

            if len(profiles) == 2:

                ids = [profile["id"] for profile in profiles]

                print(f"\nPerfiles vinculados: {ids}")

                confirmation = input(
                    "¿Pertenecen a la misma persona? (s/n): "
                ).strip().lower()

                if confirmation != "s":
                    raise RuntimeError("Vinculación no autorizada.")

                password = getpass(
                    "Contraseña compartida de los perfiles: "
                )

                valid_password = all(
                    verify_password(password, profile["password"])
                    for profile in profiles
                )

                del password

                if not valid_password:
                    raise RuntimeError(
                        "Las credenciales de los perfiles no coinciden."
                    )

        # Crear la tabla accounts
        AccountModel.__table__.create(
            bind=connection,
            checkfirst=False
        )

        # Agregar la nueva llave foránea
        connection.execute(text("""
            ALTER TABLE users
            ADD COLUMN id_account INTEGER
        """))

        # Crear las cuentas y vincular los perfiles
        for (email, identity), profiles in groups.items():

            if len(profiles) == 1:
                primary_profile = profiles[0]

            else:
                ids = [profile["id"] for profile in profiles]

                primary_id = int(input(
                    f"Indica el ID del perfil principal {ids}: "
                ))

                primary_profile = next(
                    (
                        profile for profile in profiles
                        if profile["id"] == primary_id
                    ),
                    None
                )

                if primary_profile is None:
                    raise RuntimeError("Perfil principal inválido.")

            if not primary_profile["is_active"]:
                raise RuntimeError("El perfil principal está inactivo.")

            account_id = connection.execute(
                text("""
                    INSERT INTO accounts (
                        email,
                        password,
                        identity_card,
                        primary_account_type
                    )
                    VALUES (
                        :email,
                        :password,
                        :identity_card,
                        :primary_account_type
                    )
                    RETURNING id_account
                """),
                {
                    "email": email,
                    "password": primary_profile["password"],
                    "identity_card": identity,
                    "primary_account_type":
                        primary_profile["account_type"].lower()
                }
            ).scalar_one()

            for profile in profiles:

                connection.execute(
                    text("""
                        UPDATE users
                        SET id_account = :id_account
                        WHERE id = :user_id
                    """),
                    {
                        "id_account": account_id,
                        "user_id": profile["id"]
                    }
                )

        # Verificar que todos los usuarios estén vinculados
        unlinked_users = connection.execute(text("""
            SELECT COUNT(*)
            FROM users
            WHERE id_account IS NULL
        """)).scalar_one()

        if unlinked_users != 0:
            raise RuntimeError("Existen usuarios sin cuenta vinculada.")

        # Establecer las restricciones definitivas
        connection.execute(text("""
            ALTER TABLE users
            ALTER COLUMN id_account SET NOT NULL
        """))

        connection.execute(text("""
            ALTER TABLE users
            ADD CONSTRAINT fk_users_account
            FOREIGN KEY (id_account)
            REFERENCES accounts(id_account)
        """))

        connection.execute(text("""
            ALTER TABLE users
            ADD CONSTRAINT uq_users_account_account_type
            UNIQUE (id_account, account_type)
        """))

        connection.execute(text("""
            CREATE INDEX ix_users_id_account
            ON users(id_account)
        """))

        # Verificar cantidades
        total_accounts = connection.execute(text("""
            SELECT COUNT(*) FROM accounts
        """)).scalar_one()

        total_users = connection.execute(text("""
            SELECT COUNT(*) FROM users
        """)).scalar_one()

        if total_users != len(users):
            raise RuntimeError("La cantidad de usuarios cambió.")

        if total_accounts != len(groups):
            raise RuntimeError("La cantidad de cuentas es incorrecta.")

    print("\nMigración inicial completada correctamente.")
    print(f"Cuentas creadas: {total_accounts}")
    print(f"Perfiles conservados: {total_users}")


if __name__ == "__main__":

    try:
        migrate_accounts()

    except Exception as error:
        print(f"\nMigración cancelada: {type(error).__name__}")
        print("Los cambios de la transacción fueron revertidos.")
        raise SystemExit(1)