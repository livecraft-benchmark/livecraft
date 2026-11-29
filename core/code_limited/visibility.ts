import type { Bot } from "mineflayer";
import { Vec3 } from "vec3";

const origin = (bot: Bot) => bot.entity.position.offset(0, bot.entity.height * 0.9, 0);
function clearRay(bot: Bot, target: Vec3, targetBlock?: Vec3): boolean {
  const eye = origin(bot), delta = target.minus(eye), distance = delta.norm();
  if (distance < 0.01) return true;
  const hit = (bot.world as any).raycast(eye, delta.normalize(), distance + 0.01);
  return !hit || (targetBlock !== undefined && hit.position.equals(targetBlock)) ||
    hit.intersect.distanceTo(eye) >= distance - 0.01;
}

// Multiple samples allow a visible face/edge rather than requiring the block's centre.
export function blockVisible(bot: Bot, position: Vec3): boolean {
  const pos = position.floored();
  if (!bot.blockAt(pos)) return false;
  const center = pos.offset(0.5, 0.5, 0.5);
  const points = [center, pos.offset(.01,.5,.5), pos.offset(.99,.5,.5),
    pos.offset(.5,.01,.5), pos.offset(.5,.99,.5), pos.offset(.5,.5,.01), pos.offset(.5,.5,.99)];
  return points.some(p => clearRay(bot, p, pos));
}

export function entityVisible(bot: Bot, entity: any): boolean {
  if (!entity?.position || entity.isValid === false) return false;
  const h = entity.height ?? 1, w = (entity.width ?? .6) * .4, p = entity.position;
  return [p.offset(0, h*.7, 0), p.offset(0, h*.25, 0),
    p.offset(w,h*.5,0), p.offset(-w,h*.5,0), p.offset(0,h*.5,w), p.offset(0,h*.5,-w)]
    .some(target => clearRay(bot, target));
}

// A view-only proxy: never mutates the real bot's entity map or action capabilities.
export function visibleBot(bot: Bot): Bot {
  const entities = Object.fromEntries(Object.entries(bot.entities)
    .filter(([, en]) => en === bot.entity || entityVisible(bot, en)));
  const players = Object.fromEntries(Object.entries(bot.players ?? {})
    .filter(([, player]) => player.entity && entities[player.entity.id]));
  return new Proxy(bot, { get(target, key) {
    if (key === "entities") return entities;
    if (key === "players") return players;
    if (key === "blockAt") return (p: Vec3, ...args: any[]) =>
      blockVisible(bot, p) ? (bot.blockAt as any)(p, ...args) : null;
    return Reflect.get(target, key);
  } });
}
