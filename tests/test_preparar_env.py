from scripts import preparar_env


def test_crea_env_y_carga_solo_lo_respondido(tmp_path):
    (tmp_path / ".env.example").write_text(
        "# comentario\nBROKER_ORIGIN=http://localhost:8000\n"
        "BROKER_GOOGLE_CLIENT_ID=\nBROKER_AI_ADMIN_EMAILS=\n",
        encoding="utf-8",
    )
    respuestas = iter(["123-ejemplo.apps.googleusercontent.com", ""])
    preparar_env.main(tmp_path, lambda _: next(respuestas))
    texto = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "BROKER_GOOGLE_CLIENT_ID=123-ejemplo.apps.googleusercontent.com" in texto
    assert "BROKER_AI_ADMIN_EMAILS=\n" in texto
    assert "BROKER_ORIGIN=http://localhost:8000" in texto


def test_no_pisa_lo_cargado_ni_vuelve_a_preguntar(tmp_path):
    (tmp_path / ".env").write_text(
        "BROKER_GOOGLE_CLIENT_ID=ya-cargado\nBROKER_AI_ADMIN_EMAILS=dueno@ejemplo.com\n",
        encoding="utf-8",
    )

    def no_preguntar(_):
        raise AssertionError("no debía preguntar")

    preparar_env.main(tmp_path, no_preguntar)
    assert "ya-cargado" in (tmp_path / ".env").read_text(encoding="utf-8")
