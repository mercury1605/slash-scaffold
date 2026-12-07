/** Parses a route parameter as a positive integer, or responds 400. */
import { BadRequestException, type PipeTransform } from '@nestjs/common';

export class ParseIdPipe implements PipeTransform<string, number> {
  transform(value: string): number {
    const id = Number(value);
    if (!Number.isInteger(id) || id <= 0)
      throw new BadRequestException('Task id must be a positive integer.');
    return id;
  }
}
