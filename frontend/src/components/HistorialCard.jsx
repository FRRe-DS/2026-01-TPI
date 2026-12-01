// Historial de viajes (RF-2.4) y calificación al conductor (RF-2.5).
// Los viajes se consultan a través de M2 (que le pregunta a M6); si M6 no responde (503),
// se muestra un aviso amigable sin romper el resto de la pantalla.
import { useEffect, useState } from 'react'
import {
  Alert, Badge, Button, Card, Group, Loader, Modal, Pagination, Rating, Stack, Text, Textarea, Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'

import { listarViajes, calificarConductor } from '../api'

const POR_PAGINA = 5
const formatoFecha = new Intl.DateTimeFormat('es-AR', { dateStyle: 'medium', timeStyle: 'short' })

const ESTADOS = {
  COMPLETED: { color: 'teal', texto: 'Completado' },
  IN_PROGRESS: { color: 'blue', texto: 'En curso' },
  CANCELLED: { color: 'gray', texto: 'Cancelado' },
  PENDING_ARRIVAL: { color: 'yellow', texto: 'Esperando conductor' },
  DRIVER_ARRIVED: { color: 'cyan', texto: 'Conductor en puerta' },
}

const VEHICULOS = {
  AUTO: 'Auto',
  MOTO: 'Moto',
}

export default function HistorialCard({ clienteId }) {
  const [pagina, setPagina] = useState(null)
  const [numero, setNumero] = useState(0)
  const [cargando, setCargando] = useState(true)
  const [errorCarga, setErrorCarga] = useState(null)

  // Modal de calificación
  const [aCalificar, setACalificar] = useState(null)
  const [puntaje, setPuntaje] = useState(5)
  const [comentario, setComentario] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function cargar(n = numero) {
    setCargando(true)
    setErrorCarga(null)
    try {
      const datos = await listarViajes(clienteId, { page: n, size: POR_PAGINA })
      setPagina(datos)
      setNumero(n)
    } catch (e) {
      const mensaje = e.status === 503
        ? 'El servicio de viajes no responde. Probá de nuevo en un rato.'
        : e.message
      setErrorCarga(mensaje)
    } finally {
      setCargando(false)
    }
  }

  useEffect(() => {
    cargar(0)
  }, [clienteId])

  function abrirModal(viaje) {
    setACalificar(viaje)
    setPuntaje(5)
    setComentario('')
  }

  async function enviarCalificacion(evento) {
    evento.preventDefault()
    if (!aCalificar || puntaje < 1) return

    setEnviando(true)
    // El comentario es opcional: si está vacío no se manda (el contrato no admite null)
    const cuerpo = { viajeId: aCalificar.viajeId, puntaje }
    if (comentario.trim()) {
      cuerpo.comentario = comentario.trim()
    }

    try {
      await calificarConductor(clienteId, cuerpo)
      notifications.show({ color: 'teal', message: '¡Gracias por calificar tu viaje!' })
      setACalificar(null)
      await cargar(numero)
    } catch (e) {
      let mensaje = e.message
      if (e.status === 503) {
        mensaje = 'El servicio de viajes no responde. Probá de nuevo en un rato.'
      } else if (e.status === 409) {
        mensaje = 'Ya calificaste este viaje.'
      } else if (e.status === 422) {
        mensaje = 'Solo se pueden calificar viajes terminados.'
      }
      notifications.show({ color: 'red', title: 'No se pudo enviar la calificación', message: mensaje })
      if (e.status === 409) {
        setACalificar(null)
        await cargar(numero)
      }
    } finally {
      setEnviando(false)
    }
  }

  return (
    <Card withBorder padding="lg">
      <Group justify="space-between" mb="md">
        <Title order={4}>Mis viajes</Title>
        <Button variant="subtle" size="xs" onClick={() => cargar(numero)} loading={cargando && Boolean(pagina)}>
          Actualizar
        </Button>
      </Group>

      {cargando && !pagina && <Group justify="center"><Loader size="sm" /></Group>}

      {errorCarga && (
        <Alert color="red" variant="light" title="No se pudo cargar el historial">
          <Stack gap="xs" align="flex-start">
            <Text size="sm">{errorCarga}</Text>
            <Button size="xs" variant="light" color="red" onClick={() => cargar(numero)}>
              Reintentar
            </Button>
          </Stack>
        </Alert>
      )}

      {!errorCarga && pagina && pagina.totalElementos === 0 && (
        <Text c="dimmed" size="sm">Todavía no hiciste viajes.</Text>
      )}

      {!errorCarga && pagina && pagina.items.length > 0 && (
        <Stack gap="xs">
          {pagina.items.map((v) => {
            const infoEstado = ESTADOS[v.estado] ?? { color: 'gray', texto: v.estado }
            const fecha = v.finalizadoEn ?? v.iniciadoEn

            return (
              <Card key={v.viajeId} withBorder padding="sm">
                <Group justify="space-between" align="flex-start" wrap="nowrap">
                  <Stack gap={4} style={{ minWidth: 0 }}>
                    <Group gap="xs">
                      <Badge size="sm" variant="light" color={infoEstado.color}>
                        {infoEstado.texto}
                      </Badge>
                      {v.tipoVehiculo && (
                        <Badge size="sm" variant="outline" color="gray">
                          {VEHICULOS[v.tipoVehiculo] ?? v.tipoVehiculo}
                        </Badge>
                      )}
                      {fecha && (
                        <Text size="xs" c="dimmed">
                          {formatoFecha.format(new Date(fecha))}
                        </Text>
                      )}
                    </Group>

                    <Text size="sm" fw={500}>
                      {v.origen ?? 'Origen sin especificar'} → {v.destino ?? 'Destino sin especificar'}
                    </Text>
                  </Stack>

                  {v.estado === 'COMPLETED' && !v.calificado && (
                    <Button size="xs" variant="light" onClick={() => abrirModal(v)}>
                      Calificar
                    </Button>
                  )}

                  {v.calificado && (
                    <Text size="xs" c="dimmed" fw={500} style={{ whiteSpace: 'nowrap' }}>
                      Ya calificaste este viaje
                    </Text>
                  )}
                </Group>
              </Card>
            )
          })}
        </Stack>
      )}

      {!errorCarga && pagina && pagina.totalPaginas > 1 && (
        <Group justify="center" mt="md">
          {/* Mantine numera desde 1 y la API desde 0 */}
          <Pagination size="sm" total={pagina.totalPaginas} value={numero + 1} onChange={(p) => cargar(p - 1)} />
        </Group>
      )}

      <Modal
        opened={aCalificar !== null}
        onClose={() => setACalificar(null)}
        title="Calificar al conductor"
      >
        <form onSubmit={enviarCalificacion}>
          <Stack>
            <Text size="sm" c="dimmed">
              {aCalificar?.origen ?? 'Origen'} → {aCalificar?.destino ?? 'Destino'}
            </Text>

            <div>
              <Text size="sm" fw={500} mb={4}>Puntaje</Text>
              <Rating value={puntaje} onChange={setPuntaje} size="lg" />
            </div>

            <Textarea
              label="Comentario (opcional)"
              placeholder="Contanos cómo fue el viaje"
              maxLength={500}
              autosize
              minRows={3}
              value={comentario}
              onChange={(e) => setComentario(e.target.value)}
            />
            <Text size="xs" c="dimmed" ta="right">{comentario.length}/500</Text>

            <Group justify="flex-end">
              <Button variant="default" onClick={() => setACalificar(null)}>Cancelar</Button>
              <Button type="submit" loading={enviando} disabled={puntaje < 1}>Enviar</Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Card>
  )
}